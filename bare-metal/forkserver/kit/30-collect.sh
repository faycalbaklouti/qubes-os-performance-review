#!/bin/bash
# Usage: RUN_ID=... 30-collect.sh [root@dom0-host]
# Copies the run (records, raw files, event log) from dom0 and writes the A/B report.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
p2f_load_config "${1:-}"
: "${RUN_ID:?set RUN_ID to the run to collect}"
mkdir -p "$RESULTS_DIR"
d0 "tar -C $P2F_RD/results -czf - $(printf '%q' "$RUN_ID")" | tar -C "$RESULTS_DIR" -xzf -
dir=$RESULTS_DIR/$RUN_ID
python3 "$FORK_DIR/analysis/analyze.py" --version-env "$BUILD_DIR/version.env" \
    --out "$dir/REPORT.md" --csv "$dir/runs.csv" --summary-json "$dir/summary.json" "$dir/runs.jsonl"
echo "report: $dir/REPORT.md"
