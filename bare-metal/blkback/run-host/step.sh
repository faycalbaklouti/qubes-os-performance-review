#!/usr/bin/env bash
# Usage: run-host/step.sh <name> <command...>   (on the AWS host; detaches, logs to results/perf2bm-dom0/run-logs/<name>.log)
set -euo pipefail
K=$(cd "$(dirname "$0")/.." && pwd)
name=$1
shift
L=$K/results/perf2bm-dom0/run-logs
mkdir -p "$L"
export BBKIT_SSH_CONFIG=$K/run-host/ssh_config RESULTS=$K/results/perf2bm-dom0
setsid -f bash -c 'echo "### $(date -u +%FT%TZ) START $0: $*"; "$@"; rc=$?; echo "### $(date -u +%FT%TZ) STEP-EXIT rc=$rc"' "$name" "$@" > "$L/$name.log" 2>&1 < /dev/null
echo "started $name -> $L/$name.log"
