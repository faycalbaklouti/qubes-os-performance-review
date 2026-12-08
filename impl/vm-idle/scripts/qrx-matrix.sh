#!/bin/bash
# qubes-core-qrexec verification matrix (clang ASan/UBSan, socket vchan).
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
S=$I/scratch
L=$I/logs
T=$I/scripts/qrx-run-tests.sh
NEW="no_wakeups_when_idle or signal_mask or sigterm"
for w in qrx-upstream-newtests qrx-wakeup-only qrx-final; do
    $T $S/$w -v -k "$NEW" qrexec/tests/socket/agent.py > $L/$w-newtests.txt 2>&1
    echo "$w newtests rc=$?"
    $T $S/$w -v -s qrexec/tests/socket/test_vmidle_extra.py > $L/$w-extra.txt 2>&1
    echo "$w extra rc=$?"
done
for w in qrx-upstream-pure qrx-final; do
    $T $S/$w > $L/$w-fullsuite.txt 2>&1
    echo "$w fullsuite rc=$?"
done
echo MATRIX-DONE
