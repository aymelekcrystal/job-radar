"""Optional watcher for a private helper: when a person reacts or replies to the helper bot's messages in Slack,
start the helper's quick workflow so the change is acted on within minutes. Also starts the helper's twice-daily
run when GitHub skipped its schedule. Reads only; keeps no data on disk.
Env (all optional; without them nothing runs): SLACK_BOT_TOKEN, SYNC_DISPATCH_TOKEN (a fine-grained GitHub token
that can only start workflows of the helper's private repository)."""
import calendar, hashlib, json, os, time

import requests

SLACK = "https://slack.com/api/"


class Watch:
    def __init__(self):
        self.slack = (os.getenv("SLACK_BOT_TOKEN") or "").strip()
        self.gh = (os.getenv("SYNC_DISPATCH_TOKEN") or "").strip()
        self.on = bool(self.slack and self.gh)
        self.sig = None
        self.bot = None
        self.repo = None
        self.next = 0.0
        self.seen = []          # recent signatures: a value seen before is not a new action
        self.parts = {}
        self.last_dispatch = 0.0
        self.mail_done = None   # backup start of the helper's three daily mail checks
        self.slot_done = None   # backup start of the helper's twice-daily run (GitHub's own schedule can be skipped)

    def _s(self, method, **params):
        r = requests.get(SLACK + method, params=params, headers={"Authorization": f"Bearer {self.slack}"}, timeout=20).json()
        if not r.get("ok"):
            raise RuntimeError(f"slack {method}: {r.get('error')}")
        return r

    def signature(self):
        if not self.bot:
            self.bot = self._s("auth.test")["user_id"]
        parts = []
        chans = self._s("conversations.list", types="public_channel,private_channel", exclude_archived="true", limit=200)["channels"]
        oldest = str(time.time() - 14 * 86400)
        for c in chans:
            if not c.get("is_member"):
                continue
            for m in self._s("conversations.history", channel=c["id"], oldest=oldest, limit=100).get("messages", []):
                if m.get("user") != self.bot and not m.get("bot_id"):
                    continue                          # only the helper's own posts matter
                # only what people did: their reactions and their thread replies (the bot's own are ignored)
                reacts = sorted(f"{r['name']}:{','.join(sorted(h))}" for r in m.get("reactions", []) if (h := [u for u in r.get("users", []) if u != self.bot]))
                people = sorted(u for u in m.get("reply_users", []) if u != self.bot)
                parts.append([c["id"], m["ts"], reacts, people, m.get("latest_reply", "") if people else ""])
        now = {f"{p[0]}/{p[1]}": json.dumps(p[2:]) for p in parts}
        if self.parts:
            diff = sorted(k for k in set(now) | set(self.parts) if now.get(k) != self.parts.get(k))
            if diff:
                print(f"slack watch: {len(diff)} message(s) changed", flush=True)   # counts only: this log is public
        self.parts = now
        return hashlib.sha256(json.dumps(sorted(parts)).encode()).hexdigest()

    def _repo(self):
        # the token is limited to the helper's repository: the only private repo it can see
        r = requests.get("https://api.github.com/user/repos", params={"per_page": 100, "visibility": "private"},
                         headers={"Authorization": f"Bearer {self.gh}", "Accept": "application/vnd.github+json"}, timeout=20).json()
        names = [x["full_name"] for x in r if isinstance(x, dict) and x.get("private")] if isinstance(r, list) else []
        if len(names) != 1:
            raise RuntimeError(f"dispatch token should see exactly one private repo, sees {len(names)}")
        return names[0]

    def dispatch(self, inputs=None, workflow="quick.yml"):
        self.repo = self.repo or self._repo()
        body = {"ref": "main", **({"inputs": inputs} if inputs else {})}
        r = requests.post(f"https://api.github.com/repos/{self.repo}/actions/workflows/{workflow}/dispatches", json=body,
                          headers={"Authorization": f"Bearer {self.gh}", "Accept": "application/vnd.github+json"}, timeout=20)
        if r.status_code != 204:
            raise RuntimeError(f"dispatch failed: HTTP {r.status_code}")

    def backup_run(self, t=None, slots=((2, 17), (8, 17), (14, 17), (20, 17))):
        """GitHub runs scheduled workflows late or not at all at busy times (Crystal 2026-12-13: "15:17 was an hour
        ago, why has it not started?"): 2 minutes after each of the helper's run times (UTC), if no run of it has
        started since, start one. A late scheduled run that comes after it finds the slot taken and stops at once."""
        t = int(t or time.time())                    # whole seconds: a slot must compare equal on the next call
        now = time.gmtime(t)
        day = t - (now.tm_hour * 3600 + now.tm_min * 60 + now.tm_sec)
        due = [day + h * 3600 + m * 60 for h, m in slots]
        due = [d for d in due + [d - 86400 for d in due] if 2 * 60 <= t - d <= 4 * 3600]
        if not due or self.slot_done == due[0]:
            return
        self.repo = self.repo or self._repo()
        r = requests.get(f"https://api.github.com/repos/{self.repo}/actions/workflows/run.yml/runs", params={"per_page": 5},
                         headers={"Authorization": f"Bearer {self.gh}", "Accept": "application/vnd.github+json"}, timeout=20)
        if r.status_code != 200:
            raise RuntimeError(f"run list failed: HTTP {r.status_code}")
        started = [calendar.timegm(time.strptime(x["created_at"], "%Y-%m-%dT%H:%M:%SZ")) for x in r.json().get("workflow_runs", [])]
        if not any(s >= due[0] - 600 for s in started):
            self.dispatch(workflow="run.yml")
            print("slack watch: helper run started (backup for a skipped schedule)", flush=True)
        self.slot_done = due[0]

    def backup_mail(self, t=None, slots=((15, 0), (19, 30), (21, 45))):
        """Her mail check times (10:00, 14:30, 16:45 New York, winter time; UTC here). GitHub skipped these schedules
        too: 3 minutes after each, if its scheduled quick run has not started, start the mail check."""
        t = int(t or time.time())                    # whole seconds: a slot must compare equal on the next call
        now = time.gmtime(t)
        day = t - (now.tm_hour * 3600 + now.tm_min * 60 + now.tm_sec)
        due = [d for d in (day + h * 3600 + m * 60 for h, m in slots) if 3 * 60 <= t - d <= 40 * 60]
        if not due or self.mail_done == due[-1]:
            return
        self.repo = self.repo or self._repo()
        r = requests.get(f"https://api.github.com/repos/{self.repo}/actions/workflows/quick.yml/runs", params={"per_page": 5, "event": "schedule"},
                         headers={"Authorization": f"Bearer {self.gh}", "Accept": "application/vnd.github+json"}, timeout=20)
        if r.status_code != 200:
            raise RuntimeError(f"run list failed: HTTP {r.status_code}")
        started = [calendar.timegm(time.strptime(x["created_at"], "%Y-%m-%dT%H:%M:%SZ")) for x in r.json().get("workflow_runs", [])]
        if not any(s >= due[-1] - 300 for s in started):
            self.dispatch(inputs={"act": "mail"})
            print("slack watch: mail check started (backup for a skipped schedule)", flush=True)
        self.mail_done = due[-1]

    def tick(self, every=120):
        """Call often; checks Slack at most every `every` seconds. Never raises."""
        if not self.on or time.time() < self.next:
            return False
        self.next = time.time() + every
        try:
            self.backup_run()
            self.backup_mail()
            sig = self.signature()
            if self.sig is None or sig == self.sig or sig in self.seen:
                self.sig = sig                             # first look, nothing new, or a state seen before
                self.seen = (self.seen + [sig])[-20:]
                return False
            if time.time() - self.last_dispatch < 300:
                return False                               # at most one start per 5 minutes; retried next tick
            self.dispatch()
            self.last_dispatch = time.time()
            self.sig = sig
            self.seen = (self.seen + [sig])[-20:]
            print("slack watch: change seen, helper started", flush=True)
            changed = True
            return changed
        except Exception as e:
            print(f"slack watch: {_err(e)}", flush=True)
            self.next = time.time() + 600                  # back off on errors
            return False


def _err(e):
    """Error text safe for a public log: our own messages (Slack error codes, HTTP status), else only the kind of
    error (network errors carry URLs that name the private repository)."""
    return str(e)[:120] if isinstance(e, RuntimeError) else type(e).__name__


def start_buttons(watch):
    """Slack buttons (Gönder / Atla) arrive over Socket Mode: a websocket this job keeps open while it runs.
    Each press starts the helper's quick workflow with the job id, the button and who pressed it (the helper
    checks that it was the owner). Needs SLACK_APP_TOKEN (xapp-, connections:write) and SYNC_DISPATCH_TOKEN."""
    import threading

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
                try:
                    watch.dispatch({"job": a["value"][:200], "act": a["action_id"], "user": user[:20]})
                    print(f"slack button: {a['action_id']} started", flush=True)
                except Exception as e:
                    print(f"slack button: {_err(e)}", flush=True)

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

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t
