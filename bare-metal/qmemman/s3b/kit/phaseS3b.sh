#!/bin/bash
# perf2bm scenario 3b (dom0): one series, the arms in the given order, K repeats per run, recorder every 0.1 s.
# Copy of kit2/phaseS3.sh with the s3b paths and names. Usage: MODE=start|short phaseS3b.sh SERIES K ARM...
set -u
Q=/root/perf2bm-s3b
SER=$1; K=$2; shift 2
exec >> $Q/runs/phaseS3b-$SER.log 2>&1
trap '$Q/bin/arm.sh restore; echo "PHASE_S3B_EXIT $(date -u +%FT%TZ)"' EXIT
n=0
for kind in "$@"; do
  n=$((n + 1)); name=s3b$SER-$n-$kind
  echo "== $(date -u +%FT%TZ) $name mode=${MODE:-start}"
  REC_S=0.1 $Q/bin/scen.sh "$name" "$kind" $Q/qmemman-info.conf act-s3b.sh "$K" "${MODE:-start}"
  echo "== $(date -u +%FT%TZ) end $name $(ls $Q/runs/$name/done 2>&1)"
done
echo "PHASE_S3B_DONE $(date -u +%FT%TZ)"
