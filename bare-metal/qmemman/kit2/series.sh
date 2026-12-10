#!/bin/bash
# perf2bm: one stock -> patched -> stock series (dom0). Usage: series.sh SERIES WARMUP_S WINDOW_S
set -u
Q=/root/perf2bm-qm; S=$1; WARM=$2; WIN=$3
exec >> "$Q/runs/series-$S.log" 2>&1
trap '$Q/bin/arm.sh restore; echo "SERIES_EXIT $(date -u +%FT%TZ)"' EXIT
i=0
for kind in stock patched stock; do
  i=$((i+1)); arm=s${S}w$i-$kind
  echo "== $(date -u +%FT%TZ) window $arm start"
  $Q/bin/arm.sh start "$arm" "$kind" $Q/qmemman-info.conf
  $Q/bin/driver2.sh "$arm" "perf2bm-qmd-$arm" "$WARM" "$WIN"
  echo "== $(date -u +%FT%TZ) window $arm end: $(ls $Q/runs/$arm/done 2>&1)"
done
echo "SERIES_DONE $(date -u +%FT%TZ)"
