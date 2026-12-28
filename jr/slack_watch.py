"""Optional watcher for a private helper: when a person reacts or replies to the helper bot's messages in Slack,
start the helper's quick workflow so the change is acted on within minutes. Also the helper's clock: its private
repository spends paid-for Actions minutes and GitHub started its schedules hours late, so this always-on loop (a
public repository, free minutes) starts its twice-daily run and her three mail checks. Reads only; no data on disk.
Env (all optional; without them nothing runs): SLACK_BOT_TOKEN, SYNC_DISPATCH_TOKEN (a fine-grained GitHub token
that can only start workflows of the helper's private repository)."""
import calendar, hashlib, hmac, json, os, threading, time
from pathlib import Path

import requests

SLACK = "https://slack.com/api/"


RUN_SLOTS = ((2, 17), (14, 17))              # the helper's two daily runs (UTC); its own repo has no schedule
MAIL_ET = ((10, 0), (14, 30), (16, 45))      # her mail checks, New York time


def mail_slots(t=None):
    """Her mail check times as UTC (hour, minute) for the day of t: they follow New York's clock through the year."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    off = datetime.fromtimestamp(t or time.time(), ZoneInfo("America/New_York")).utcoffset().total_seconds() / 3600
    return tuple((int(h - off) % 24, m) for h, m in MAIL_ET)


MAIL_SLOTS = ((15, 0), (19, 30), (21, 45))   # winter-time values, kept for tests
ALERT_MARK = "Daily Sync durdu"               # the warning's first words: how a restarted loop finds its own warning
ALERT_TEXT = (":warning: *" + ALERT_MARK + ".* Son iki tur GitHub'da başlayamadı. Yeni ilan hazırlanmıyor ve e-posta kontrolü "
              "yapılmıyor. Tarayıcından gönderim bundan etkilenmez. Claude'a \"Daily Sync durdu\" yazman yeterli.")
BATCH_WAIT = 45                              # Atla presses within this many seconds of each other share one run


# what the last process had seen, handed to the next one: one-way marks only (this file is committed to a public repository)
MARKS = Path(__file__).resolve().parent.parent / "data" / "watch.json"


class Watch:
    def _mark(self, k, v):
        return hmac.new(self.slack.encode(), f"{k}|{v}".encode(), hashlib.sha256).hexdigest()[:16]

    def _handed(self):
        """The marks the process before this one left, if they are from the last day."""
        if not getattr(self, "slack", ""):
            return None
        try:
            d = json.loads(MARKS.read_text())
            return set(d["marks"]) if time.time() - float(d["at"]) < 86400 else None
        except Exception:
            return None

    def __init__(self):
        self.slack = (os.getenv("SLACK_BOT_TOKEN") or "").strip()
        self.gh = (os.getenv("SYNC_DISPATCH_TOKEN") or "").strip()
        self.on = bool(self.slack and self.gh)
        self.bot = None
        self.repo = None
        self.next = 0.0
        self.parts = None       # message -> what people did on it, at the last look
        self.seen = set()       # (message, what people did) pairs seen before: never a new action twice
        self.pending = False    # a new action waits for the 5-minute spacing
        self.last_dispatch = 0.0
        self.mail_done = None   # mail check slot already handled
        self.slot_done = None   # run slot already handled
        self.lock = threading.Lock()
        self.send_lock = threading.Lock()   # one flush at a time: a final flush waits for one that is sending
        self.presses = []       # Atla presses waiting to be sent as one run: (job id, user)
        self.first_press = 0.0
        self.last_press = 0.0

    def _s(self, method, **params):
        r = requests.get(SLACK + method, params=params, headers={"Authorization": f"Bearer {self.slack}"}, timeout=20).json()
        if not r.get("ok"):
            raise RuntimeError(f"slack {method}: {r.get('error')}")
        return r

    def touched(self):
        """The helper bot's messages (last 14 days) that people reacted to or answered in the thread, with what they
        did. The bot's own posts, edits and deletions are left out: they never need a run (before 2026-12-15 every
        full run's new posts started an empty quick run, about one wasted Actions minute each)."""
        if not self.bot:
            self.bot = self._s("auth.test")["user_id"]
        out = {}
        chans = self._s("conversations.list", types="public_channel,private_channel", exclude_archived="true", limit=200)["channels"]
        oldest = str(time.time() - 14 * 86400)
        for c in chans:
            if not c.get("is_member"):
                continue
            for m in self._history(c["id"], oldest):
                if m.get("user") != self.bot and not m.get("bot_id"):
                    continue                          # only the helper's own posts matter
                reacts = sorted(f"{r['name']}:{','.join(sorted(h))}" for r in m.get("reactions", []) if (h := [u for u in r.get("users", []) if u != self.bot]))
                people = sorted(u for u in m.get("reply_users", []) if u != self.bot)
                if reacts or people:
                    out[f"{c['id']}/{m['ts']}"] = json.dumps([reacts, people, m.get("latest_reply", "") if people else ""])
        return out

    def _history(self, channel, oldest, pages=40):
        """The channel's messages since `oldest`, newest first, following Slack's pages (100 per page)."""
        cursor = None
        for _ in range(pages):
            r = self._s("conversations.history", channel=channel, oldest=oldest, limit=100, **({"cursor": cursor} if cursor else {}))
            yield from r.get("messages", [])
            cursor = (r.get("response_metadata") or {}).get("next_cursor")
            if not (r.get("has_more") and cursor):
                return

    def changed(self, now):
        """Messages whose people-actions are new since the last look. A message that drops out (deleted, older than
        14 days) or comes back unchanged is not new. Call remember(now) once the new ones are handled."""
        if self.parts is None:
            # the first look of a new process: a thread reply of the last ten minutes fell into the hand-over and is new
            fresh = []
            for k, v in now.items():
                try:
                    if time.time() - float(json.loads(v)[2] or 0) < 600:
                        fresh.append(k)
                except (ValueError, TypeError, IndexError):
                    pass
            # what was done while no process was looking (a reaction during the hand-over): anything the process
            # before this one had not seen
            handed = self._handed()
            if handed is not None:
                fresh += [k for k, v in now.items() if self._mark(k, v) not in handed]
            return sorted(set(fresh))
        return sorted(k for k, v in now.items() if (k, v) not in self.seen)

    def remember(self, now):
        self.seen.update(now.items())
        if len(self.seen) > 5000:
            self.seen = set(now.items())
        try:
            if not getattr(self, "slack", ""):
                return
            marks = sorted(self._mark(k, v) for k, v in now.items())
            if marks != getattr(self, "_marks", None):
                MARKS.parent.mkdir(exist_ok=True)
                tmp = MARKS.with_suffix(".tmp")
                tmp.write_text(json.dumps({"at": int(time.time()), "marks": marks}))
                tmp.replace(MARKS)
                self._marks = marks
        except Exception:
            pass                                           # the hand-over note is a help, never a reason to stop

    def _repo(self):
        # the token is limited to the helper's repository: the only private repo it can see
        head = {"Authorization": f"Bearer {self.gh}", "Accept": "application/vnd.github+json"}
        r = requests.get("https://api.github.com/user/repos", params={"per_page": 100, "visibility": "private"}, headers=head, timeout=20).json()
        names = [x["full_name"] for x in r if isinstance(x, dict) and x.get("private")] if isinstance(r, list) else []
        if len(names) == 1:
            return names[0]
        if names:
            raise RuntimeError(f"dispatch token should see exactly one private repo, sees {len(names)}")
        # the helper's repository was made public (2026-12-23: every slot run, mail check and Slack press stopped,
        # because no private repo was left to find): it is the owner's one other repository with the helper's workflows
        me = (os.getenv("GITHUB_REPOSITORY") or "").lower()
        r = requests.get("https://api.github.com/user/repos", params={"per_page": 100, "affiliation": "owner"}, headers=head, timeout=20).json()
        found = []
        for x in r if isinstance(r, list) else []:
            if not isinstance(x, dict) or x.get("fork") or x.get("archived") or (x.get("full_name") or "").lower() == me:
                continue
            ok = all(requests.get(f"https://api.github.com/repos/{x['full_name']}/actions/workflows/{w}", headers=head, timeout=20).status_code == 200
                     for w in ("run.yml", "quick.yml"))
            if ok:
                found.append(x["full_name"])
        if len(found) != 1:
            raise RuntimeError(f"helper repository not found: {len(found)} repositories have its workflows")
        return found[0]

    def dispatch(self, inputs=None, workflow="quick.yml"):
        self.repo = self.repo or self._repo()
        body = {"ref": "main", **({"inputs": inputs} if inputs else {})}
        r = requests.post(f"https://api.github.com/repos/{self.repo}/actions/workflows/{workflow}/dispatches", json=body,
                          headers={"Authorization": f"Bearer {self.gh}", "Accept": "application/vnd.github+json"}, timeout=20)
        if r.status_code != 204:
            raise RuntimeError(f"dispatch failed: HTTP {r.status_code}")

    def _runs(self, workflow):
        """Recent runs of a helper workflow: (start time, run name)."""
        self.repo = self.repo or self._repo()
        r = requests.get(f"https://api.github.com/repos/{self.repo}/actions/workflows/{workflow}/runs", params={"per_page": 20},
                         headers={"Authorization": f"Bearer {self.gh}", "Accept": "application/vnd.github+json"}, timeout=20)
        if r.status_code != 200:
            raise RuntimeError(f"run list failed: HTTP {r.status_code}")
        return [(calendar.timegm(time.strptime(x["created_at"], "%Y-%m-%dT%H:%M:%SZ")), x.get("display_title") or "")
                for x in r.json().get("workflow_runs", [])]

    def full_run_busy(self):
        """A full run is going or waiting: it reads Slack and mail itself, and quick.yml would only skip (a billed
        minute) and her action would wait for the next full run. Starts are held back until it is done."""
        self.repo = self.repo or self._repo()
        for status in ("in_progress", "queued"):
            r = requests.get(f"https://api.github.com/repos/{self.repo}/actions/workflows/run.yml/runs", params={"per_page": 20, "status": status},
                             headers={"Authorization": f"Bearer {self.gh}", "Accept": "application/vnd.github+json"}, timeout=20)
            if r.status_code != 200:
                raise RuntimeError(f"run list failed: HTTP {r.status_code}")
            # only full runs read Slack and mail; a manual recheck or check does not, so it holds nothing back
            if any((x.get("display_title") or "") in ("slot run", "run") for x in r.json().get("workflow_runs", [])):
                return True
        return False

    def health(self, t=None):
        """The helper stopped without anyone noticing on 2026-12-22 (its runs failed to start for two days). Once an
        hour: when its last two full runs both failed, say so in the Slack channel the helper posts to most, at most
        every 3 days. A restarted loop finds its own earlier warning in the channel and stays quiet."""
        t = int(t or time.time())
        if t < getattr(self, "health_next", 0):
            return False
        self.health_next = t + 3600
        self.repo = self.repo or self._repo()
        r = requests.get(f"https://api.github.com/repos/{self.repo}/actions/workflows/run.yml/runs", params={"per_page": 20, "status": "completed"},
                         headers={"Authorization": f"Bearer {self.gh}", "Accept": "application/vnd.github+json"}, timeout=20)
        if r.status_code != 200:
            raise RuntimeError(f"run list failed: HTTP {r.status_code}")
        done = [(calendar.timegm(time.strptime(x["created_at"], "%Y-%m-%dT%H:%M:%SZ")), x.get("conclusion") or "")
                for x in r.json().get("workflow_runs", []) if (x.get("display_title") or "") in ("slot run", "run")][:2]
        bad = ("failure", "startup_failure", "timed_out")
        if len(done) < 2 or not all(c in bad for _, c in done) or t - done[0][0] > 36 * 3600:
            return False
        chans = [c["id"] for c in self._s("conversations.list", types="public_channel,private_channel", exclude_archived="true", limit=200)["channels"] if c.get("is_member")]
        last = {}
        for c in chans:
            msgs = self._s("conversations.history", channel=c, oldest=str(t - 14 * 86400), limit=50).get("messages", [])
            if any(ALERT_MARK in (m.get("text") or "") and float(m.get("ts", 0)) > t - 3 * 86400 for m in msgs):
                return False                             # already said in the last 3 days
            if msgs:
                last[c] = max(float(m.get("ts", 0)) for m in msgs)
        if not last:
            return False
        self._s("chat.postMessage", channel=max(last, key=last.get), text=ALERT_TEXT)
        print("slack watch: warned that the helper's runs are failing", flush=True)
        return True

    @staticmethod
    def _due(t, slots, after, until):
        """Slot times (today's and yesterday's) that are between `after` and `until` seconds ago."""
        now = time.gmtime(t)
        day = t - (now.tm_hour * 3600 + now.tm_min * 60 + now.tm_sec)
        due = [day + h * 3600 + m * 60 for h, m in slots]
        return sorted(d for d in due + [d - 86400 for d in due] if after <= t - d <= until)

    def run_slot(self, t=None, slots=RUN_SLOTS):
        """The helper's twice-daily run. Its own repository has no schedule since 2026-12-15 (GitHub started those
        runs minutes to nine hours late, each late start billed in minutes; one redid a whole run): from 1 minute
        after a slot (up to 4 hours, in case this loop was restarting), if no run started since, start one."""
        t = int(t or time.time())                    # whole seconds: a slot must compare equal on the next call
        due = self._due(t, slots, 60, 4 * 3600)
        if not due or self.slot_done == due[-1]:
            return
        if not any(s >= due[-1] - 600 and name in ("slot run", "run") for s, name in self._runs("run.yml")):
            self.dispatch({"slot": "yes"}, workflow="run.yml")
            print("slack watch: helper run started", flush=True)
        self.slot_done = due[-1]

    def mail_slot(self, t=None, slots=None):
        """Her mail checks, from 1 minute after each slot (up to 40 minutes): if no run named "mail check" started
        since the slot (a restarted loop must not start a second one), start it."""
        t = int(t or time.time())
        due = self._due(t, slots or mail_slots(t), 60, 40 * 60)
        if not due or self.mail_done == due[-1]:
            return
        if not any(s >= due[-1] - 60 and name == "mail check" for s, name in self._runs("quick.yml")):
            if self.full_run_busy():
                return                                   # asked again next tick, inside the 40-minute window
            self.dispatch(inputs={"act": "mail"})
            print("slack watch: mail check started", flush=True)
        self.mail_done = due[-1]

    def press(self, job, user, now=None):
        """An Atla press from the Socket Mode thread: queued, sent with the presses that follow it closely."""
        now = now or time.time()
        with self.lock:
            if not self.presses:
                self.first_press = now
            if (job, user) not in self.presses:
                self.presses.append((job, user))
            self.last_press = now

    def flush_presses(self, now=None, force=False):
        """Send queued presses as one run once none came for BATCH_WAIT seconds (at most 3 minutes after the
        first). One run per presser (the helper checks the presser is its owner); ids one per line, under ~900
        characters per run."""
        if not self.send_lock.acquire(timeout=60 if force else 0):
            return 0
        try:
            return self._flush(now, force)
        finally:
            self.send_lock.release()

    def _flush(self, now, force):
        now = now or time.time()
        with self.lock:
            if not self.presses or not (force or now - self.last_press >= BATCH_WAIT or now - self.first_press >= 180):
                return 0
            batch, self.presses = self.presses, []
        sent = 0
        by_user = {}
        for job, user in batch:
            by_user.setdefault(user, []).append(job)
        for user, jobs in by_user.items():
            chunk = []
            for job in jobs + [None]:
                if job is not None and len("\n".join(chunk + [job])) <= 900:
                    chunk.append(job)
                    continue
                if chunk:
                    try:
                        self.dispatch({"job": "\n".join(chunk), "act": "ds_skip", "user": user})
                        sent += 1
                        print(f"slack button: {len(chunk)} press(es) started", flush=True)
                    except Exception as e:
                        print(f"slack button: {_err(e)}", flush=True)
                        with self.lock:              # retried at the next flush
                            self.presses = [(j, user) for j in chunk] + self.presses
                            self.first_press = self.last_press = now
                chunk = [job] if job is not None else []
        return sent

    def bot_only(self, key, old, new):
        """True when the only change on a message is a newer thread reply, and every reply since the last look is the
        bot's own (outcome notes, screenshots, questions it posts): no run needed for that."""
        o, n = json.loads(old), json.loads(new)
        if o[:2] != n[:2] or not o[2]:
            return False
        channel, ts = key.split("/", 1)
        msgs = self._s("conversations.replies", channel=channel, ts=ts, oldest=o[2], limit=200).get("messages", [])
        return all(m.get("user") == self.bot or m.get("bot_id") for m in msgs if m.get("ts") != ts and float(m.get("ts", 0)) > float(o[2]))

    def tick(self, every=120):
        """Call often; checks Slack at most every `every` seconds. Never raises. The run slot, the mail slot and the
        Slack look are tried separately, so a failure in one never holds up the others."""
        self.flush_presses()
        if not self.on or time.time() < self.next:
            return False
        self.next = time.time() + every
        failed = False
        for part in (self.run_slot, self.mail_slot, self.health):
            try:
                part()
            except Exception as e:
                print(f"slack watch: {_err(e)}", flush=True)
                failed = True
        started = False
        try:
            now = self.touched()
            old = self.parts or {}
            new = [k for k in self.changed(now) if not (k in old and self.bot_only(k, old[k], now[k]))]
            self.parts = now
            self.remember(now)                             # only after every check above worked: nothing is lost
            if new:
                print(f"slack watch: {len(new)} new action(s) of people", flush=True)   # counts only: this log is public
                self.pending = True
            if self.pending and time.time() - self.last_dispatch >= 300 and not self.full_run_busy():
                self.dispatch()                            # at most one start per 5 minutes; none while a full run goes
                self.last_dispatch = time.time()
                self.pending = False
                started = True
                print("slack watch: helper started", flush=True)
        except Exception as e:
            print(f"slack watch: {_err(e)}", flush=True)
            failed = True
        if failed:
            self.next = time.time() + 600                  # back off on errors
        return started


def _err(e):
    """Error text safe for a public log: our own messages (Slack error codes, HTTP status), else only the kind of
    error (network errors carry URLs that name the private repository)."""
    return str(e)[:120] if isinstance(e, RuntimeError) else type(e).__name__


def start_buttons(watch):
    """Slack buttons (Gönder / Atla) arrive over Socket Mode: a websocket this job keeps open while it runs.
    Presses are queued and sent together once none came for BATCH_WAIT seconds: one quick run with the job ids (one
    per line), the button and who pressed it (the helper checks that it was the owner); a row of Atla presses costs
    one Actions minute instead of one each. Needs SLACK_APP_TOKEN (xapp-, connections:write) and SYNC_DISPATCH_TOKEN."""
    app = (os.getenv("SLACK_APP_TOKEN") or "").strip()
    if not (app and watch.gh):
        print(f"slack buttons: off (app token {'set' if app else 'missing'}, dispatch {'ready' if watch.gh else 'missing'})", flush=True)
        return None

    def handle(ws, raw):
        try:
            m = json.loads(raw)
        except ValueError:
            return
        if m.get("envelope_id"):
            ws.send(json.dumps({"envelope_id": m["envelope_id"]}))      # ack within 3 s
        p = m.get("payload") or {}
        if m.get("type") != "interactive" or p.get("type") != "block_actions":
            return
        user = (p.get("user") or {}).get("id", "")
        for a in p.get("actions", []):
            if a.get("action_id") == "ds_skip" and a.get("value"):   # Gönder / Düzelt are links (her Chrome does the work)
                watch.press(a["value"][:200], user[:20])               # sent as one run with presses that follow
                print("slack button: ds_skip queued", flush=True)
                shown(p.get("response_url") or "")

    def shown(url):
        """Sil (ds_skip) answered at once (2026-12-28: "Atla does nothing"): the helper's run needs a minute or two to
        delete the review, so the message turns into one grey line right away. Slack's response_url needs no token;
        it is never printed (this log is public)."""
        if not url.startswith("https://hooks.slack.com/"):
            return
        try:
            requests.post(url, json={"replace_original": True, "text": "Silindi",
                                     "blocks": [{"type": "context", "elements": [{"type": "mrkdwn", "text": ":wastebasket: Silindi: bu ilan bir daha gelmeyecek. Mesaj birazdan kanaldan kalkar."}]}]},
                          timeout=10)
        except Exception as e:
            print(f"slack button: {_err(e)}", flush=True)

    def flusher():
        while True:                                        # presses go out even while the main loop waits on Telegram
            time.sleep(5)
            watch.flush_presses()

    def run():
        import websocket                                   # websocket-client
        while True:
            try:
                r = requests.post(SLACK + "apps.connections.open", headers={"Authorization": f"Bearer {app}"}, timeout=20).json()
                if not r.get("ok"):
                    print(f"slack buttons: {r.get('error')}", flush=True)
                    time.sleep(300)
                    continue
                print("slack buttons: connected", flush=True)
                websocket.WebSocketApp(r["url"], on_message=handle).run_forever(ping_interval=30, ping_timeout=10)
            except Exception as e:
                print(f"slack buttons: {_err(e)}", flush=True)
            time.sleep(5)                                  # Slack asks clients to reconnect now and then

    threading.Thread(target=flusher, daemon=True).start()
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t
