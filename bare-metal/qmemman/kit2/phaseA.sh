#!/bin/bash
# perf2bm phase A (dom0, churn running): scenarios 9, 5, 7, 2; the arm that goes first alternates.
set -u
Q=/root/perf2bm-qm
exec >> $Q/runs/phaseA.log 2>&1
trap '$Q/bin/arm.sh restore; echo "PHASE_A_EXIT $(date -u +%FT%TZ)"' EXIT
run() { echo "== $(date -u +%FT%TZ) $*"; $Q/bin/scen.sh "$@"; echo "== $(date -u +%FT%TZ) end $1 $(ls $Q/runs/$1/done 2>&1)"; }
run s9-stock stock $Q/qmemman-debug.conf act-s9.sh
run s9-patched patched $Q/qmemman-debug.conf act-s9.sh
run s5-patched patched $Q/qmemman-debug.conf act-s5.sh 4
run s5-stock stock $Q/qmemman-debug.conf act-s5.sh 4
run s7-stock stock $Q/qmemman-info.conf act-s7.sh
run s7-patched patched $Q/qmemman-info.conf act-s7.sh
run s2-patched patched $Q/qmemman-info.conf act-s2.sh
run s2-stock stock $Q/qmemman-info.conf act-s2.sh
echo "PHASE_A_DONE $(date -u +%FT%TZ)"
