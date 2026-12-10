#!/bin/bash
set -u
R=<lab-run>/qmemman; S=$R/s3b
mkdir -p $S/final
out=$S/final/dom0-perf2bm-s3b-final.tgz
[ -e $out ] && { echo "exists: $out"; exit 1; }
rs=$($R/bin/d0 'cd /root/perf2bm-s3b && (cd overlay && sha256sum qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py) > overlay-sha256-s3b.txt && tar -czf /root/perf2bm-s3b-final.tgz --exclude=overlay --exclude=patched-files . && sha256sum /root/perf2bm-s3b-final.tgz | cut -c1-64' < /dev/null)
$R/bin/d0 'cat /root/perf2bm-s3b-final.tgz && rm -f /root/perf2bm-s3b-final.tgz' < /dev/null > $out
ls=$(sha256sum $out | cut -c1-64)
if [ "$rs" = "$ls" ]; then echo "FINAL_FETCH_OK sha256=$ls size=$(stat -c %s $out)"; else echo "FINAL_FETCH_SHA_MISMATCH dom0=$rs aws=$ls"; exit 1; fi
tar -tzf $out | wc -l
tar -xzOf $out ./overlay-sha256-s3b.txt
