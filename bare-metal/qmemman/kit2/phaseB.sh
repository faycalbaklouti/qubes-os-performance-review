#!/bin/bash
# perf2bm phase B (dom0, churn stopped = idle desktop): scenarios 1, 8, 4; the arm that goes first alternates.
set -u
Q=/root/perf2bm-qm
exec >> $Q/runs/phaseB.log 2>&1
trap '$Q/bin/arm.sh restore; echo "PHASE_B_EXIT $(date -u +%FT%TZ)"' EXIT
. $Q/bin/lib.sh
run() { echo "== $(date -u +%FT%TZ) $*"; $Q/bin/scen.sh "$@"; echo "== $(date -u +%FT%TZ) end $1 $(ls $Q/runs/$1/done 2>&1)"; }
echo "== $(date -u +%FT%TZ) churn stop"; churn_stop
run s1-stock stock $Q/qmemman-info.conf act-s1.sh
run s1-patched patched $Q/qmemman-info.conf act-s1.sh
run s8-patched patched $Q/qmemman-info.conf act-s8.sh
run s8-stock stock $Q/qmemman-info.conf act-s8.sh
run s4-stock stock $Q/qmemman-info.conf act-s4.sh
run s4-patched patched $Q/qmemman-info.conf act-s4.sh
echo "PHASE_B_DONE $(date -u +%FT%TZ)"
