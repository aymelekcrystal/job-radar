"""Optional watcher for a private helper: when a person reacts or replies to the helper bot's messages in Slack,
start the helper's quick workflow so the change is acted on within minutes. Reads only; keeps no data on disk.
Env (all optional; without them nothing runs): SLACK_BOT_TOKEN, SYNC_DISPATCH_TOKEN (a fine-grained GitHub token
that can only start workflows of the helper's private repository)."""
import hashlib, json, os, time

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
                print(f"slack watch: changed {len(diff)}: " + "; ".join(f"{k} {self.parts.get(k)} -> {now.get(k)}" for k in diff[:3])[:400], flush=True)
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

    def dispatch(self):
        self.repo = self.repo or self._repo()
        r = requests.post(f"https://api.github.com/repos/{self.repo}/actions/workflows/quick.yml/dispatches", json={"ref": "main"},
                          headers={"Authorization": f"Bearer {self.gh}", "Accept": "application/vnd.github+json"}, timeout=20)
        if r.status_code != 204:
            raise RuntimeError(f"dispatch failed: HTTP {r.status_code}")

    def tick(self, every=120):
        """Call often; checks Slack at most every `every` seconds. Never raises."""
        if not self.on or time.time() < self.next:
            return False
        self.next = time.time() + every
        try:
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
            print(f"slack watch: {str(e)[:120]}", flush=True)
            self.next = time.time() + 600                  # back off on errors
            return False
