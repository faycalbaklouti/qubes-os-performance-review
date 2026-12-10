#!/bin/bash
# perf2b2 window driver (dom0). Usage: driver.sh ARM UNIT WARMUP_S WINDOW_S
# Starts the recorder, waits WARMUP_S, then marks a WINDOW_S counting window
# (monotonic times + qmemmand CPU at both ends), then saves state and journal.
set -u
ARM=$1; UNIT=$2; WARM=$3; WIN=$4
D=/tmp/perf2b2/$ARM
mkdir -p "$D"
exec > "$D/driver.log" 2>&1
mono() { python3 -c 'import time; print("%.6f" % time.monotonic())'; }
cpu() {
  local p
  p=$(systemctl show -p MainPID --value "$UNIT")
  echo "pid=$p ticks=$(sed 's/.*) //' /proc/$p/stat | awk '{print $12+$13}') $(systemctl show -p CPUUsageNSec "$UNIT")"
}
snap() {
  date -u +%FT%T.%NZ > "$D/$1-date.txt"
  qvm-ls --running > "$D/$1-qvm-ls-running.txt" 2>&1
  xl list > "$D/$1-xl-list.txt" 2>&1
  ps -eo pid,ppid,lstart,args --sort=pid > "$D/$1-ps.txt"
  systemctl show -p Id,MainPID,ActiveState,SubState,ExecMainStartTimestampMonotonic "$UNIT" > "$D/$1-unit.txt"
  systemctl is-active qubes-qmemman >> "$D/$1-unit.txt"
  p=$(systemctl show -p MainPID --value "$UNIT"); tr '\0' '\n' < /proc/$p/environ | grep -E '^PYTHONPATH=' >> "$D/$1-unit.txt" || echo "PYTHONPATH unset" >> "$D/$1-unit.txt"
  tr '\0' ' ' < /proc/$p/cmdline >> "$D/$1-unit.txt"; echo >> "$D/$1-unit.txt"
}
START_EPOCH=$(date +%s)
echo "driver start epoch=$START_EPOCH mono=$(mono) arm=$ARM unit=$UNIT warm=$WARM win=$WIN"
python3 /tmp/perf2b2/bundle/rec.py "$D/rec.txt" 1 &
REC=$!
snap pre
sleep "$WARM"
echo "T0 mono=$(mono) $(cpu)"
sleep "$WIN"
echo "T1 mono=$(mono) $(cpu)"
snap post
kill "$REC"
journalctl -u "$UNIT" -o short-monotonic --no-pager > "$D/journal-unit.txt" 2>&1
journalctl -b -o short-monotonic --no-pager --since "@$START_EPOCH" > "$D/journal-all.txt" 2>&1
echo "driver end mono=$(mono)"
touch "$D/done"
