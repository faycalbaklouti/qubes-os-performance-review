#!/bin/bash
# vm-idle v2: committed tests on all trees, then full suites (main + release4.3).
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
S=$I/scratch
L=$I/logs
T=$I/scripts/qrx-run-tests.sh
for w in cs-upstream cs-wakeup-only cs-branch cs-r43 cs-r43-branch; do
    timeout 900 $T $S/$w -v -k "no_wakeups_when_idle or sigterm_not_blocked" qrexec/tests/socket/agent.py > $L/v2-$w-committed.txt 2>&1
    echo "$w committed-tests rc=$?"
done
for t in fs-upstream:$S/fs-upstream branch:$I/qubes-core-qrexec fs-r43:$S/fs-r43 r43-branch:$S/qrx-r43-branch; do
    n=${t%%:*}; d=${t#*:}
    timeout 1800 $T $d > $L/v2-fullsuite-$n.txt 2>&1
    echo "$n fullsuite rc=$?"
    grep -oE "^qrexec/tests/[^ ]+ (PASSED|FAILED|ERROR|SKIPPED)" $L/v2-fullsuite-$n.txt | sort > $L/v2-fullsuite-$n.outcomes
done
echo V2-DONE
