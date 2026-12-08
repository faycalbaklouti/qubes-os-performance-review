#!/bin/bash
cd /srv/qubes-lab/runs/perf-broad-20261208/verify-impl-vm-idle-fable
for t in up fix r43 r43fix; do
  cp scripts/test_fable_adv.py trees/$t/qrexec/tests/socket/
  FABLE_SHIM=/srv/qubes-lab/runs/perf-broad-20261208/verify-impl-vm-idle-fable/scripts/shim.so timeout 900 scripts/run.sh $t -s -q qrexec/tests/socket/test_fable_adv.py > logs/adv-$t-full.txt 2>&1
  echo "$t rc=$?" >> logs/adv-summary.txt
  grep -E "^\.?RESULT|passed|failed|^E  |runtime error|AddressSanitizer" logs/adv-$t-full.txt | sed "s/^\.RESULT/RESULT/" | cut -c1-240 > logs/adv-$t.txt
done
echo DONE >> logs/adv-summary.txt
