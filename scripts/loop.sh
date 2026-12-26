#!/usr/bin/env bash
# Keeps scanning every 15 minutes inside one workflow run, then starts the next run itself.
# GitHub's own "schedule" trigger turned out to fire only every few hours for this repo,
# so the hourly schedule is only a watchdog that restarts this loop if it ever stops.
set -u
ARGS="${1:-}"
WF="radar.yml"

save() {
  # a file cut in the middle of a write is never committed: the last whole copy stays
  for f in docs/jobs.json docs/desc.json data/state.json; do
    [ -f "$f" ] || continue
    python3 -c "import json,sys; json.load(open(sys.argv[1]))" "$f" 2>/dev/null || { echo "::warning::$f is not whole: restored"; git checkout -- "$f" 2>/dev/null || true; }
  done
  git add docs/jobs.json docs/desc.json data 2>/dev/null
  git diff --cached --quiet && return 0
  git commit -q -m "radar: update"
  git pull -q --rebase --autostash || { git rebase --abort 2>/dev/null; git pull -q --no-rebase -X ours || true; }
  git push -q || true
}

# before the restart trap is set, so a missing key fails this run instead of restarting it over and over
[ -n "${APPLIED_KEY:-}" ] || { echo "::error::APPLIED_KEY secret is missing: the Applied button will not work"; exit 1; }

{ [ -n "${SLACK_BOT_TOKEN:-}" ] && [ -n "${SYNC_DISPATCH_TOKEN:-}" ]; } || echo "::notice::Slack watcher off (SLACK_BOT_TOKEN / SYNC_DISPATCH_TOKEN not set)"
[ -n "${SYNC_KEY:-}" ] || echo "::notice::SYNC_KEY is not set: no applied-list copy for the private helper"

git config user.name "job-radar"
git config user.email "job-radar@users.noreply.github.com"

if [ -n "$ARGS" ]; then                       # manual one-off run with arguments
  python radar.py $ARGS; rc=$?
  save
  exit $rc
fi

others() {
  gh api "repos/$GITHUB_REPOSITORY/actions/workflows/$WF/runs?status=in_progress&per_page=20" \
    --jq "[.workflow_runs[] | select(.id != $GITHUB_RUN_ID) | select((.display_title // \"\") | endswith(\"(one-off)\") | not)] | length" 2>/dev/null || echo 0
}
tries=1; [ "${GITHUB_EVENT_NAME:-}" = "workflow_dispatch" ] && tries=6
for i in $(seq 1 $tries); do
  [ "$(others)" = "0" ] && break
  [ "$i" = "$tries" ] && { echo "another run is already looping; nothing to do"; exit 0; }
  sleep 30
done

next() {
  [ -n "${NEXT_DONE:-}" ] && return 0
  NEXT_DONE=1
  for i in 1 2 3; do gh workflow run "$WF" --ref main && { echo "next run started"; return 0; }; sleep 10; done
}
# only the poller is waited for: the lists sync may run for half an hour, and the next run gives up after 150 s
finish() { [ -n "${POLL:-}" ] && { kill "$POLL" 2>/dev/null; wait "$POLL" 2>/dev/null; }; save; next; }
# whatever happens, save and hand over to a fresh run. A TERM ends the script through the EXIT trap: it used to run
# finish and then go on scanning without the poller and without a hand-over at the end
trap finish EXIT
trap 'exit 143' TERM INT

# poll.py runs for the whole job, so changes to it (or jr/) also restart the loop
sig() { git rev-parse HEAD:scripts/loop.sh HEAD:.github/workflows/$WF HEAD:requirements.txt HEAD:poll.py HEAD:jr 2>/dev/null | tr '\n' ' '; }
START_SIG="$(sig)"
END=$(( $(date +%s) + 5*3600 + 15*60 ))
python poll.py "$END" & POLL=$!                 # answers the Telegram "Applied" button within seconds
(timeout 1800 python radar.py --sync-lists > /tmp/sync.log 2>&1; echo "lists sync finished ($?)") &   # new companies, daily
while [ "$(date +%s)" -lt "$END" ]; do
  git pull -q --rebase --autostash || true     # pick up config/code changes between scans
  if [ "$(sig)" != "$START_SIG" ]; then echo "loop definition changed; restarting"; break; fi
  python radar.py || echo "scan failed (continuing)"
  save
  hour=$(TZ=America/New_York date +%-H)
  step=900; { [ "$hour" -ge 23 ] || [ "$hour" -lt 7 ]; } && step=3600   # hourly overnight
  now=$(date +%s); wait=$(( step - now % step ))
  [ "$wait" -lt 120 ] && wait=$(( wait + step ))
  if [ $(( now + wait )) -ge "$END" ]; then break; fi   # never sleep past the end: the job would be killed before restarting
  sleep "$wait" & wait $!      # in the background, so a TERM is acted on at once and not after the sleep
done
next
