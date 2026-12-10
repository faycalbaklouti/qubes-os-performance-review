#!/bin/bash
# perf2bm scenario 3b (AWS): fetch dom0 run directories into s3b/runs/ with sha256 checks.
# Copy of kit2/fetch.sh with the s3b paths. Usage: fetch.sh NAME...   (directories under dom0 /root/perf2bm-s3b/runs/)
set -u
R=<lab-run>/qmemman; S=$R/s3b
mkdir -p "$S/runs"
for n in "$@"; do
  rs=$("$R/bin/d0" "cd /root/perf2bm-s3b/runs && tar -czf /root/perf2bm-s3b/$n.tgz $n && sha256sum /root/perf2bm-s3b/$n.tgz | cut -c1-64" < /dev/null)
  "$R/bin/d0" "cat /root/perf2bm-s3b/$n.tgz && rm -f /root/perf2bm-s3b/$n.tgz" < /dev/null > "$S/runs/$n.tgz"
  ls=$(sha256sum "$S/runs/$n.tgz" | cut -c1-64)
  if [ "$rs" = "$ls" ]; then
    tar -C "$S/runs" -xzf "$S/runs/$n.tgz" && echo "$n sha256=$ls OK"
  else
    echo "$n SHA_MISMATCH dom0=$rs aws=$ls"
  fi
done
