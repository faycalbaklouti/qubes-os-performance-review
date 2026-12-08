#!/bin/bash
# qmemman-fix live measurement (dom0): DUR s of xenstore monitoring while pb-qmm-1 runs the oscillation.
# usage: measure.sh LABEL DUR QMEMMAND_PID
set -u
L=$1; DUR=$2; QPID=$3
B=/tmp/qmm-live
D=$B/$L
mkdir -p "$D"
cd "$B" || exit 1
qcpu() { awk '{print $14+$15}' "/proc/$QPID/stat"; }
qvm-run -p --no-gui -u root pb-qmm-1 'sh -s' < ticks.sh > "$D/ticks-before.txt" 2>&1
c0=$(qcpu); t0=$(date +%s.%N)
python3 mon.py "$((DUR + 5))" "$D/mon.json" > "$D/mon.txt" 2>&1 &
MON=$!
sleep 2
qvm-run -p --no-gui pb-qmm-1 "python3 - $DUR" < osc.py > "$D/workload.txt" 2>&1
wait "$MON"
c1=$(qcpu); t1=$(date +%s.%N)
qvm-run -p --no-gui -u root pb-qmm-1 'sh -s' < ticks.sh > "$D/ticks-after.txt" 2>&1
echo "qmemmand pid $QPID cpu_ticks $((c1 - c0)) wall_s $(python3 -c "print(round($t1-$t0,1))")" > "$D/qmemmand-cpu.txt"
for f in mon.txt workload.txt ticks-before.txt ticks-after.txt qmemmand-cpu.txt; do echo "--- $f"; cat "$D/$f"; done
