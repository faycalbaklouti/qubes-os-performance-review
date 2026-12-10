#!/bin/bash
# perf2bm scenario 3b (AWS): copy the s3b kit and the PR's patched files (the lane's overlay-build) into dom0.
set -u
R=<lab-run>/qmemman; S=$R/s3b; Q=/root/perf2bm-s3b
tar -C $S/kit -cf - . | $R/bin/d0 "mkdir -p $Q/bin $Q/runs && tar -C $Q/bin -xf - && chmod 755 $Q/bin/*.sh && cd $Q/bin && sha256sum -c SHA256SUMS"
echo "kit push rc=$?"
tar -C $R/overlay-build/patched -cf - qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py | $R/bin/d0 "mkdir -p $Q/patched-files && tar -C $Q/patched-files -xf - && cd $Q/patched-files && sha256sum qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py"
echo "patched push rc=$?"
