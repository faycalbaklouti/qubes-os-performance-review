#!/bin/bash
cd /srv/qubes-lab/runs/perf-broad-20261208/verify-impl-vm-idle-fable
for t in up wo fix r43 r43fix; do
  timeout 900 scripts/run.sh $t -v -k "no_wakeups_when_idle or sigterm_not_blocked" qrexec/tests/socket/agent.py > logs/committed-$t.txt 2>&1
  echo "$t rc=$?" >> logs/committed-summary.txt
done
echo DONE >> logs/committed-summary.txt
