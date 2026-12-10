#!/bin/bash
# perf2bm window driver (dom0). Adapted from the nested-lab driver.sh (sha256 d707009c...):
# paths under /root/perf2bm-qm, recorder rec2.py (rec.py + Xen free memory and dom0
# MemAvailable/pswpin/pswpout once a second), T0/T1 lines also carry the wall clock.
# Usage: driver2.sh ARM UNIT WARMUP_S WINDOW_S
set -u
ARM=$1; UNIT=$2; WARM=$3; WIN=$4
Q=/root/perf2bm-qm
D=$Q/runs/$ARM
mkdir -p "$D"
exec > "$D/driver.log" 2>&1
mono() { python3 -c 'import time; print("%.6f" % time.monotonic())'; }
cpu() {
  local p
  p=$(systemctl show -p MainPID --value "$UNIT")
  echo "pid=$p ticks=$(sed 's/.*) //' /proc/$p/stat | awk '{print $12+$13}') $(systemctl show -p CPUUsageNSec "$UNIT") wall=$(date +%s.%N)"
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
  { cat /proc/loadavg; xl info | grep -E 'free_memory|total_memory'; who; } > "$D/$1-host.txt" 2>&1
}
START_EPOCH=$(date +%s)
echo "driver start epoch=$START_EPOCH mono=$(mono) arm=$ARM unit=$UNIT warm=$WARM win=$WIN"
python3 $Q/bin/rec2.py "$D/rec.txt" 1 &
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
