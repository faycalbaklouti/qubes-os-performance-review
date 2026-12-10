#!/bin/bash
set -u
R=/srv/qubes-lab/runs/perf2-bm-20261210/qmemman
mkdir -p $R/final
rs=$($R/bin/d0 'cd /root/perf2bm-qm && (cd overlay && sha256sum qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py) > overlay-sha256.txt && tar -czf /root/perf2bm-qm-final.tgz --exclude=overlay --exclude=patched-files . && sha256sum /root/perf2bm-qm-final.tgz | cut -c1-64' < /dev/null)
$R/bin/d0 'cat /root/perf2bm-qm-final.tgz && rm -f /root/perf2bm-qm-final.tgz' < /dev/null > $R/final/dom0-perf2bm-qm-final.tgz
ls=$(sha256sum $R/final/dom0-perf2bm-qm-final.tgz | cut -c1-64)
if [ "$rs" = "$ls" ]; then echo "FINAL_FETCH_OK sha256=$ls size=$(stat -c %s $R/final/dom0-perf2bm-qm-final.tgz)"; else echo "FINAL_FETCH_SHA_MISMATCH dom0=$rs aws=$ls"; exit 1; fi
tar -tzf $R/final/dom0-perf2bm-qm-final.tgz | wc -l
tar -xzf $R/final/dom0-perf2bm-qm-final.tgz -C $R/final ./overlay-sha256.txt ./bin/SHA256SUMS && cat $R/final/overlay-sha256.txt
