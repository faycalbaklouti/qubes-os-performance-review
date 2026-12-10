#!/bin/bash
set -u
R=/srv/qubes-lab/runs/perf2-bm-20261210/qmemman
cd $R
A="s9-stock s9-patched s5-patched s5-stock s7-stock s7-patched s2-patched s2-stock"
bash kit2/fetch.sh $A
$R/bin/d0 "cat /root/perf2bm-qm/runs/phaseA.log" < /dev/null > runs/phaseA.log
for a in $A; do python3 kit2/scenan.py runs/$a > runs/$a/scenan.out 2>&1; echo "$a scenan rc=$?"; done
