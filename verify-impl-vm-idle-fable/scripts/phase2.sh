#!/bin/bash
cd /srv/qubes-lab/runs/perf-broad-20261208/verify-impl-vm-idle-fable
L=logs
CS=qrexec/tests/socket/test_vmidle_childstate.py
for t in up wo fix r43 r43fix fix2; do
  cp /srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle/scripts/test_vmidle_childstate.py scripts/test_fable_adv.py trees/$t/qrexec/tests/socket/
  timeout 600 scripts/run.sh $t -v -s $CS > $L/cs-$t-user.txt 2>&1; echo "$t cs-user rc=$?" >> $L/phase2-summary.txt
  sudo unshare -m sh -c "mount --bind /srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle/deps/pam.d /etc/pam.d && cd /srv/qubes-lab/runs/perf-broad-20261208/verify-impl-vm-idle-fable/trees/$t && exec env -i PATH=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle/venv/bin:/usr/bin:/bin HOME=/root USER=root LOGNAME=root ASAN_OPTIONS=leak_check_at_exit=0 PYTHONDONTWRITEBYTECODE=1 timeout 600 /srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle/venv/bin/python -m pytest -p no:cacheprovider -v -s $CS" > $L/cs-$t-root.txt 2>&1; echo "$t cs-root rc=$?" >> $L/phase2-summary.txt
  grep -ohE "(STATE|SIGTERM) .*" $L/cs-$t-user.txt $L/cs-$t-root.txt | sort > $L/cs-$t.txt
done
for t in up fix r43 r43fix fix2; do
  timeout 1200 scripts/run.sh $t -v qrexec/tests --deselect qrexec/tests/socket/test_fable_adv.py --deselect $CS > $L/full-$t.txt 2>&1; echo "$t full rc=$?" >> $L/phase2-summary.txt
  grep -oE "^qrexec/tests/[^ ]+ (PASSED|FAILED|ERROR|SKIPPED)" $L/full-$t.txt | sort > $L/full-$t.outcomes
done
for n in 1 2 3; do
  FABLE_FLOODERS=$n timeout 300 scripts/run.sh fix -s -q qrexec/tests/socket/test_fable_adv.py -k test_c_ 2>&1 | grep -E "RESULT" | sed "s/^\.//" >> $L/flood-fix.txt
done
FABLE_SHIM=/srv/qubes-lab/runs/perf-broad-20261208/verify-impl-vm-idle-fable/scripts/shim.so timeout 900 scripts/run.sh fix2 -s -q qrexec/tests/socket/test_fable_adv.py > $L/adv-fix2-full.txt 2>&1
grep -E "^\.?RESULT|passed|failed|^E  |runtime error|AddressSanitizer" $L/adv-fix2-full.txt | sed "s/^\.RESULT/RESULT/" | cut -c1-240 > $L/adv-fix2.txt
timeout 300 scripts/run.sh fix2 -v -k "no_wakeups_when_idle or sigterm_not_blocked" qrexec/tests/socket/agent.py > $L/committed-fix2.txt 2>&1
echo DONE >> $L/phase2-summary.txt
