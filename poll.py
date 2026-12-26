#!/usr/bin/env python3
"""Telegram listener that runs beside the scanner: handles the "Mark as applied" button, /applied,
greets new chats with their ID and remembers tabs created by hand.

Usage: python poll.py <unix time to stop at>
"""
import hashlib
import html, json, os, signal, sys, time
from datetime import datetime, timezone
from pathlib import Path

import requests

from jr.notify import hid, markup
from jr.vault import load_applied, save_applied, sync_copy
from jr.slack_watch import Watch, start_buttons
from jr.mail_watch import MailWatch

ROOT = Path(__file__).parent
TG, JOBS = ROOT / "data/tg.json", ROOT / "docs/jobs.json"
TOK = (os.getenv("TELEGRAM_TOKEN") or "").strip()
CHATS = [c.strip() for c in (os.getenv("TELEGRAM_CHAT_ID") or "").replace(";", ",").split(",") if c.strip()]
BASE = f"https://api.telegram.org/bot{TOK}"


def load(p, default):
    try:
        return json.loads(p.read_text())
    except Exception:
        return default


def dump(p, obj):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False))
    tmp.replace(p)                                   # atomic: the scanner never reads half a file


def call(method, **params):
    try:
        return requests.post(f"{BASE}/{method}", data=params, timeout=30).json()
    except Exception:
        return {}


def on_button(q):
    h = (q.get("data") or "")[3:]
    msg = q.get("message") or {}
    try:
        applied = load_applied()
    except Exception:                                # no/wrong key or damaged file: change nothing, say so
        call("answerCallbackQuery", callback_query_id=q["id"], text="⚠️ Applied list unavailable (key problem). Nothing changed.")
        return
    mine = next((a for a in applied if a.get("hid") == h), None)
    if mine:
        applied.remove(mine)
        note, now_applied = "Unmarked", False
    else:
        job = next((j for j in load(JOBS, {}).get("jobs", []) if hid(j["id"]) == h), None)
        lines = [l for l in (msg.get("text") or "").split("\n") if l.strip()]
        rec = {"hid": h, "applied_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if job:
            rec.update({k: job.get(k) for k in ("id", "title", "company", "url", "src", "location", "posted")})
        else:                                        # posting already closed: keep what the message says
            rec.update(title=lines[1] if len(lines) > 1 else "", company=(lines[2].split(" · ")[0] if len(lines) > 2 else ""),
                       url=next((l[7:] for l in lines if l.startswith("Apply: ")), ""))
        applied.append(rec)
        note, now_applied = "Marked as applied ✅", True
    save_applied(applied)
    call("answerCallbackQuery", callback_query_id=q["id"], text=note)
    if msg:
        call("editMessageReplyMarkup", chat_id=msg["chat"]["id"], message_id=msg["message_id"], reply_markup=markup(h, now_applied))


def on_message(m, tg):
    cid = str((m.get("chat") or {}).get("id") or "")
    if not cid:
        return
    made = m.get("forum_topic_created")
    if made and m.get("message_thread_id") and cid in CHATS:     # nothing of a stranger's chat is written down
        tg.setdefault("named", {}).setdefault(cid[-6:], {})[str(made.get("name", "")).lower()] = m["message_thread_id"]
    # an unknown chat's id is not written to the public data file: only a short one-way mark of it
    mark = hashlib.sha256(("jr-greeted:" + cid).encode()).hexdigest()[:12]
    if cid not in CHATS and mark not in tg.setdefault("greeted", []):
        tg["greeted"].append(mark)
        call("sendMessage", chat_id=cid, parse_mode="HTML",
             text=f"👋 This chat's ID is <code>{cid}</code>\nTo receive Job Radar postings here, add it to the TELEGRAM_CHAT_ID setting.")
    text = (m.get("text") or "").strip().lower()
    if text.startswith("/applied") and cid in CHATS:      # her list is private: only her own chats are answered
        try:
            applied = load_applied()
        except Exception:
            call("sendMessage", chat_id=cid, text="⚠️ Applied list unavailable (key problem).", message_thread_id=m.get("message_thread_id") or "")
            return
        applied = sorted(applied, key=lambda a: a.get("applied_at", ""), reverse=True)
        week = [a for a in applied if a.get("applied_at", "") >= datetime.fromtimestamp(time.time() - 7 * 86400, timezone.utc).isoformat()]
        rows = [f"• {html.escape(a.get('title') or '?')} — {html.escape(a.get('company') or '?')} ({a.get('applied_at', '')[:10]})" for a in applied[:25]]
        call("sendMessage", chat_id=cid, parse_mode="HTML", disable_web_page_preview="true",
             message_thread_id=m.get("message_thread_id") or "",
             text=f"<b>Applied: {len(applied)} total, {len(week)} in the last 7 days</b>\n" + ("\n".join(rows) or "Nothing marked yet."))


def main():
    until = float(sys.argv[1]) if len(sys.argv) > 1 else time.time() + 600
    if not TOK:                                  # no Telegram: the helper's clock and Slack watch still run
        watch = Watch()
        start_buttons(watch)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        mail = MailWatch(watch.dispatch if watch.gh else None, watch.full_run_busy if watch.gh else None)   # the quick mail look does not need Telegram
        try:
            while time.time() < until - 10:
                watch.tick()
                mail.tick()
                time.sleep(20)
        finally:
            watch.flush_presses(force=True)
        return
    try:
        sync_copy()                                  # first run after SYNC_KEY is added creates the copy
    except Exception as e:
        print(f"applied sync copy failed: {str(e)[:120]}")
    watch = Watch()                                  # optional: Slack clicks -> private helper (jr/slack_watch.py)
    start_buttons(watch)
    # Atla presses wait up to a few minutes to go out together: never lose them when the loop hands over (the
    # handler only exits; the finally below sends what waits, after any lock the main thread held is released)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    mail = MailWatch(watch.dispatch if watch.gh else None, watch.full_run_busy if watch.gh else None)   # optional: invitations reach Slack in minutes (jr/mail_watch.py)
    try:
        _loop(until, watch, mail)
    finally:
        watch.flush_presses(force=True)


def _loop(until, watch, mail):
    tg = load(TG, {})
    allowed = json.dumps(["message", "callback_query", "channel_post"])
    while time.time() < until - 10:
        watch.tick()
        mail.tick()
        wait = int(min(50 if not watch.on else 25, until - time.time() - 10))
        try:
            r = requests.get(f"{BASE}/getUpdates", timeout=wait + 20,
                             params={"offset": tg.get("offset", 0), "timeout": wait, "allowed_updates": allowed}).json()
        except Exception:
            time.sleep(5)
            continue
        if not r.get("ok"):
            time.sleep(15)
            continue
        for u in r.get("result", []):
            tg["offset"] = u["update_id"] + 1
            try:
                if u.get("callback_query", {}).get("data", "").startswith("ap:"):
                    on_button(u["callback_query"])
                elif u.get("message") or u.get("channel_post"):
                    on_message(u.get("message") or u.get("channel_post"), tg)
            except Exception as ex:
                print("poll: update failed:", type(ex).__name__, flush=True)
        dump(TG, tg)


if __name__ == "__main__":
    main()
