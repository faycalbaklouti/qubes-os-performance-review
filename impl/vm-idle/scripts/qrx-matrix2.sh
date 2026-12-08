#!/bin/bash
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
S=$I/scratch
L=$I/logs
T=$I/scripts/qrx-run-tests.sh
for w in qrx-upstream-newtests qrx-wakeup-only qrx-final; do
    $T $S/$w -v -s qrexec/tests/socket/test_vmidle_extra.py > $L/$w-extra.txt 2>&1
    echo "$w extra rc=$?"
done
$T $I/qubes-core-qrexec > $L/qrx-branch-fullsuite.txt 2>&1; echo "branch fullsuite rc=$?"
$T $S/qrx-r43-pure > $L/qrx-r43-pure-fullsuite.txt 2>&1; echo "r43-pure fullsuite rc=$?"
$T $S/qrx-r43 > $L/qrx-r43-patched-fullsuite.txt 2>&1; echo "r43-patched fullsuite rc=$?"
echo MATRIX2-DONE
