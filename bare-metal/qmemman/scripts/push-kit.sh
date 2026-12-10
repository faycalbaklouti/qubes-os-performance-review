
set -u
R=/srv/qubes-lab/runs/perf2-bm-20261210/qmemman; Q=/root/perf2bm-qm
tar -C $R/kit2 -cf - . | $R/bin/d0 "mkdir -p $Q/bin $Q/runs && tar -C $Q/bin -xf - && chmod 755 $Q/bin/*.sh && cd $Q/bin && sha256sum -c SHA256SUMS"
echo "kit push rc=$?"
tar -C $R/overlay-build/patched -cf - qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py | $R/bin/d0 "mkdir -p $Q/patched-files && tar -C $Q/patched-files -xf - && cd $Q/patched-files && sha256sum qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py"
echo "patched push rc=$?"
