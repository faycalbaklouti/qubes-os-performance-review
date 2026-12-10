#!/bin/bash
# perf2bm (AWS): fetch dom0 run directories into the lane's runs/ with sha256 checks.
# Usage: fetch.sh NAME...   (directories under dom0 /root/perf2bm-qm/runs/)
set -u
R=/srv/qubes-lab/runs/perf2-bm-20261210/qmemman
mkdir -p "$R/runs"
for n in "$@"; do
  rs=$("$R/bin/d0" "cd /root/perf2bm-qm/runs && tar -czf /root/perf2bm-qm/$n.tgz $n && sha256sum /root/perf2bm-qm/$n.tgz | cut -c1-64" < /dev/null)
  "$R/bin/d0" "cat /root/perf2bm-qm/$n.tgz && rm -f /root/perf2bm-qm/$n.tgz" < /dev/null > "$R/runs/$n.tgz"
  ls=$(sha256sum "$R/runs/$n.tgz" | cut -c1-64)
  if [ "$rs" = "$ls" ]; then
    tar -C "$R/runs" -xzf "$R/runs/$n.tgz" && echo "$n sha256=$ls OK"
  else
    echo "$n SHA_MISMATCH dom0=$rs aws=$ls"
  fi
done
