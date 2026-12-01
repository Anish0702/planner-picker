#!/bin/bash
# Unattended overnight timing run. Waits until START, runs 06_run_batch.py, stops it at STOP
# (the runner is resumable, so a stopped run continues next night), and logs the CPU load so
# contended timings can be spotted afterwards. Keep the machine otherwise idle while it runs.
#
#   bash scripts/night_run.sh <data_root> <START HHMM> <STOP HHMM> <extra 06 args...>
#   e.g. bash scripts/night_run.sh data/ml6 2200 0725 --no-retry
set -u
DATA_ROOT=$1; START=$2; STOP=$3; shift 3; EXTRA="$*"
REPO=$(cd "$(dirname "$0")/.." && pwd)
LOG=$REPO/$DATA_ROOT/night-$(date +%Y%m%d-%H%M).log
mkdir -p "$REPO/$DATA_ROOT"
exec >> "$LOG" 2>&1

until_epoch() {   # next occurrence of HH:MM as epoch seconds
    local t; t=$(date -d "today $1" +%s)
    [ "$t" -le "$(date +%s)" ] && t=$((t + 86400))
    echo "$t"
}

echo "$(date) waiting for $START"
start_at=$(until_epoch "${START:0:2}:${START:2:2}")
stop_at=$(until_epoch "${STOP:0:2}:${STOP:2:2}")
[ "$stop_at" -le "$start_at" ] && stop_at=$((stop_at + 86400))
while [ "$(date +%s)" -lt "$start_at" ]; do sleep 30; done

# Code must be committed, or every row would carry -dirty.
if [ -n "$(git -C "$REPO" status --porcelain -- src scripts configs robot)" ]; then
    echo "$(date) NOT started: uncommitted code"; exit 1
fi

source ~/venvs/planner/bin/activate
cd "$REPO"
( while true; do echo "$(date +%F_%T) $(cat /proc/loadavg)"; sleep 30; done ) >> "$DATA_ROOT/load.log" &
LOGGER=$!
echo "$(date) start, stop at $(date -d "@$stop_at")"
timeout $((stop_at - $(date +%s))) python scripts/06_run_batch.py --data-root "$DATA_ROOT" --workers 7 $EXTRA \
    >> "$DATA_ROOT/pilot.log" 2>&1
code=$?
pkill -f "06_run_batch.py --data-root $DATA_ROOT"; sleep 5; pkill -9 -f "06_run_batch.py --data-root $DATA_ROOT"
kill $LOGGER
echo "$(date) runner exit code $code (124 = stopped at STOP, resumable)"
echo "max 1-min load: $(awk '{print $2}' "$DATA_ROOT/load.log" | sort -n | tail -1)"
