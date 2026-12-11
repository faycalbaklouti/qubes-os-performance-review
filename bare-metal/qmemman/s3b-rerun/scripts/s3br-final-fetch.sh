#!/bin/bash
set -u
R=<lab-run>/qmemman; S=$R/s3b-rerun
mkdir -p $S/final
out=$S/final/dom0-perf2bm-s3br-final.tgz
[ -e $out ] && { echo "exists: $out"; exit 1; }
rs=$($R/bin/d0 'cd /root/perf2bm-s3br && sha256sum overlay/qubes/qmemman/systemstate.py overlay/qubes/tools/qmemmand.py overlay-fix/qubes/qmemman/systemstate.py overlay-fix/qubes/tools/qmemmand.py > overlay-sha256-s3br.txt && tar -czf /root/perf2bm-s3br-final.tgz --exclude=./overlay --exclude=./overlay-fix --exclude=./patched-files --exclude=./patched-fix-files . && sha256sum /root/perf2bm-s3br-final.tgz | cut -c1-64' < /dev/null)
$R/bin/d0 'cat /root/perf2bm-s3br-final.tgz && rm -f /root/perf2bm-s3br-final.tgz' < /dev/null > $out
ls=$(sha256sum $out | cut -c1-64)
if [ "$rs" = "$ls" ]; then echo "FINAL_FETCH_OK sha256=$ls size=$(stat -c %s $out)"; else echo "FINAL_FETCH_SHA_MISMATCH dom0=$rs aws=$ls"; exit 1; fi
tar -tzf $out | wc -l
tar -xzOf $out ./overlay-sha256-s3br.txt
