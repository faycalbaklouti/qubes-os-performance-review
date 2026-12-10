#!/bin/bash
set -u
R=/srv/qubes-lab/runs/perf2-bm-20261210/qmemman
cd $R
$R/bin/d0 "/root/perf2bm-qm/bin/collect-guest.sh phaseB" < /dev/null
B="s1-stock s1-patched s8-patched s8-stock s4-stock s4-patched"
bash kit2/fetch.sh $B guest-phaseB
$R/bin/d0 "cat /root/perf2bm-qm/runs/phaseB.log" < /dev/null > runs/phaseB.log
for a in $B; do python3 kit2/scenan.py runs/$a runs/guest-phaseB > runs/$a/scenan.out 2>&1; echo "$a scenan rc=$?"; done
