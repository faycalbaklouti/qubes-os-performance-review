#!/bin/bash
set -u
R=/srv/qubes-lab/runs/perf2-bm-20261210/qmemman
cd $R
W="s1w1-stock s1w2-patched s1w3-stock s2w1-stock s2w2-patched s2w3-stock"
bash kit2/fetch.sh $W guest-core
for f in series-1.log series-2.log; do $R/bin/d0 "cat /root/perf2bm-qm/runs/$f" < /dev/null > runs/$f; done
sha256sum kit/analyze.py
for a in $W; do
  python3 kit/analyze.py runs/$a > runs/$a/analyze.out 2>&1 || echo "analyze.py failed $a"
  python3 kit2/analyze2.py runs/$a runs/guest-core > runs/$a/analyze2.out 2>&1 || echo "analyze2.py failed $a"
  grep -c 'Suppressed' runs/$a/journal-all.txt | sed "s/^/$a journald_suppressed_lines=/"
done
python3 kit2/core-table.py runs $W > runs/core-table.md 2>&1; echo "core-table rc=$?"
cat runs/core-table.md
