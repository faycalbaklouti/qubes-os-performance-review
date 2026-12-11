#!/bin/bash
# perf2bm scenario 3b rerun (AWS): fetch dom0 run directories into s3b-rerun/runs/ with sha256 checks.
# Copy of the first 3b run's fetch.sh with the rerun's paths. Usage: fetch.sh NAME...   (directories under dom0 /root/perf2bm-s3br/runs/)
set -u
R=<lab-run>/qmemman; S=$R/s3b-rerun
mkdir -p "$S/runs"
for n in "$@"; do
  rs=$("$R/bin/d0" "cd /root/perf2bm-s3br/runs && tar -czf /root/perf2bm-s3br/$n.tgz $n && sha256sum /root/perf2bm-s3br/$n.tgz | cut -c1-64" < /dev/null)
  "$R/bin/d0" "cat /root/perf2bm-s3br/$n.tgz && rm -f /root/perf2bm-s3br/$n.tgz" < /dev/null > "$S/runs/$n.tgz"
  ls=$(sha256sum "$S/runs/$n.tgz" | cut -c1-64)
  if [ "$rs" = "$ls" ]; then
    tar -C "$S/runs" -xzf "$S/runs/$n.tgz" && echo "$n sha256=$ls OK"
  else
    echo "$n SHA_MISMATCH dom0=$rs aws=$ls"
  fi
done
