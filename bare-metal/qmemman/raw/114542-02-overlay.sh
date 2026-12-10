
set -u
Q=/root/perf2bm-qm; SP=/usr/lib/python3.13/site-packages
if [ -e $Q/overlay ]; then echo "overlay exists already"; exit 1; fi
mkdir -p $Q/overlay
cp -a $SP/qubes $Q/overlay/
find $Q/overlay/qubes -name __pycache__ -type d -prune -exec rm -rf {} +
for f in qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py; do cp -f $Q/patched-files/$f $Q/overlay/$f; done
echo "== overlay sha256"; (cd $Q/overlay && sha256sum qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py)
echo "== diff -rq installed vs overlay (only the 3 patched files expected)"; diff -rq -x __pycache__ $SP/qubes $Q/overlay/qubes
echo "== installed files unchanged"; sha256sum $SP/qubes/qmemman/systemstate.py $SP/qubes/tools/qmemmand.py /usr/bin/qmemmand /etc/qubes/qmemman.conf
cat /usr/bin/qmemmand; echo
echo "== imports"
PYTHONPATH=$Q/overlay python3 -c 'import qubes.qmemman.systemstate as s, qubes.tools.qmemmand as d; print(s.__file__, s.MIN_SURPLUS_BALANCE_INTERVAL_S, d.__file__)'
python3 -c 'import qubes.qmemman.systemstate as s; print(s.__file__, "MIN_SURPLUS" , hasattr(s, "MIN_SURPLUS_BALANCE_INTERVAL_S"))'
sed 's/^log-level = 30$/log-level = 20/' /etc/qubes/qmemman.conf > $Q/qmemman-info.conf
sed 's/^log-level = 30$/log-level = 10/' /etc/qubes/qmemman.conf > $Q/qmemman-debug.conf
echo "== conf diffs"; diff /etc/qubes/qmemman.conf $Q/qmemman-info.conf; diff /etc/qubes/qmemman.conf $Q/qmemman-debug.conf
sha256sum $Q/qmemman-info.conf $Q/qmemman-debug.conf
echo "== rec2 smoke 3 s"; timeout 3 python3 $Q/bin/rec2.py $Q/runs/rec2-smoke.txt 1; echo "timeout rc=$?"; head -12 $Q/runs/rec2-smoke.txt; xl info | grep free_memory
bash -n $Q/bin/arm.sh && bash -n $Q/bin/driver2.sh && bash -n $Q/bin/series.sh && echo BASH_SYNTAX_OK
python3 -m py_compile $Q/bin/rec2.py $Q/bin/qsamp.py $Q/bin/churn.py && echo PY_COMPILE_OK
