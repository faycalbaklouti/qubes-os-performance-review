#!/bin/bash
# perf2bm scenario 3 (dom0): one memory-short level, the arms in the given order, K growth repeats per run,
# recorder sampling every 0.1 s. Usage: [ACT=act-s3c.sh] phaseS3.sh LEVEL K ARM...   (default ACT=act-s3.sh)
set -u
Q=/root/perf2bm-qm
LEVEL=$1; K=$2; shift 2
exec >> $Q/runs/phaseS3-$LEVEL.log 2>&1
trap '$Q/bin/arm.sh restore; echo "PHASE_S3_EXIT $(date -u +%FT%TZ)"' EXIT
n=0
for kind in "$@"; do
  n=$((n + 1)); name=s3$LEVEL-$n-$kind
  echo "== $(date -u +%FT%TZ) $name"
  REC_S=0.1 $Q/bin/scen.sh "$name" "$kind" $Q/qmemman-info.conf "${ACT:-act-s3.sh}" "$K"
  echo "== $(date -u +%FT%TZ) end $name $(ls $Q/runs/$name/done 2>&1)"
done
echo "PHASE_S3_DONE $(date -u +%FT%TZ)"
