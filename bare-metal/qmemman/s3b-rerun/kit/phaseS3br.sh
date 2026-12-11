#!/bin/bash
# perf2bm scenario 3b rerun (dom0): one series, the arms in the given order (stock, patched, fix), K repeats per run,
# recorder every 0.1 s. Copy of the first run's phaseS3b.sh with the rerun's paths and names.
# Usage: MODE=start|short phaseS3br.sh SERIES K ARM...
set -u
Q=/root/perf2bm-s3br
SER=$1; K=$2; shift 2
exec >> "$Q/runs/phaseS3br-$SER.log" 2>&1
trap '$Q/bin/arm.sh restore; echo "PHASE_S3BR_EXIT $(date -u +%FT%TZ)"' EXIT
n=0
for kind in "$@"; do
  n=$((n + 1)); name=s3br$SER-$n-$kind
  echo "== $(date -u +%FT%TZ) $name mode=${MODE:-start}"
  REC_S=0.1 $Q/bin/scen.sh "$name" "$kind" $Q/qmemman-info.conf act-s3br.sh "$K" "${MODE:-start}"
  echo "== $(date -u +%FT%TZ) end $name $(ls "$Q/runs/$name/done" 2>&1)"
done
echo "PHASE_S3BR_DONE $(date -u +%FT%TZ)"
