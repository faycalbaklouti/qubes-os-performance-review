#!/usr/bin/env bash
# Usage: run-host/chain.sh 'NAME=COMMAND' ...   Runs the commands in order, one log each, stops at the first failure.
set -uo pipefail
K=$(cd "$(dirname "$0")/.." && pwd)
L=$K/results/perf2bm-dom0/run-logs
mkdir -p "$L"
for spec in "$@"; do
	name=${spec%%=*}
	cmd=${spec#*=}
	echo "### $(date -u +%FT%TZ) START $name: $cmd"
	(cd "$K" && bash -c "$cmd") > "$L/$name.log" 2>&1 < /dev/null
	rc=$?
	echo "### $(date -u +%FT%TZ) END $name rc=$rc"
	grep -E '^RESULT|HOST STOCK' "$L/$name.log" || true
	if [ "$rc" != 0 ]; then
		echo "### CHAIN STOPPED at $name"
		exit "$rc"
	fi
done
echo "### CHAIN DONE"
