#!/bin/bash
# perf2bm scenario 3b rerun (AWS): copy the dom0 kit into dom0 and check it there against kit/SHA256SUMS.
set -u
R=<lab-run>/qmemman; RR=$R/s3b-rerun; Q=/root/perf2bm-s3br
tar -C $RR/kit -cf - . | $R/bin/d0 "mkdir -p $Q/bin $Q/runs && tar -C $Q/bin -xf - && chmod 755 $Q/bin/*.sh && cd $Q/bin && sha256sum -c SHA256SUMS"
echo "kit push rc=$?"
