#!/bin/bash
# usage: measure.sh XORG-PID|:N SECONDS LABEL WORKLOAD DISPLAY
# Runs the lab's abmeas.py (unchanged) on the Xorg process and brackets it with raw clock-tick
# readings, because abmeas.py rounds CPU to 0.1 % and bare-metal values can be small.
set -euo pipefail
. /tmp/perf2bm/qube/common.sh
XP=$1
DUR=$2
LABEL=$3
WL=$4
DPY=$5
case $XP in :*) XP=$(xorg_pid "$XP") ;; esac
WP=$("$Q/workload.sh" pid "$WL")
ticks() {
    python3 - "$XP" << 'PY'
import os, sys, time
f = open('/proc/%s/stat' % sys.argv[1]).read().rsplit(')', 1)[1].split()
print('%.3f %s %s' % (time.time(), f[11], f[12]))
PY
}
F0=$("$Q/workload.sh" frames "$WL" "$DPY")
read -r T0 U0 S0 < <(ticks)
if [ "$WP" = - ]; then
    python3 "$Q/abmeas.py" "$XP" "$DUR" "$LABEL" | sed 's/^/ABMEAS /'
else
    python3 "$Q/abmeas.py" "$XP" "$DUR" "$LABEL" "$WP" | sed 's/^/ABMEAS /'
fi
read -r T1 U1 S1 < <(ticks)
F1=$("$Q/workload.sh" frames "$WL" "$DPY")
echo "XTICKS xorg_pid=$XP clk_tck=$(getconf CLK_TCK) t0=$T0 utime0=$U0 stime0=$S0 t1=$T1 utime1=$U1 stime1=$S1"
echo "WORK workload=$WL pid=$WP frames0=$F0 frames1=$F1 t0=$T0 t1=$T1"
