#!/usr/bin/env bash
# Usage: run-host/after.sh <step-log> <step.sh arguments...>
# Waits for <step-log> to end; starts the next step only after rc=0 and "HOST STOCK: yes".
set -uo pipefail
K=$(cd "$(dirname "$0")/.." && pwd)
log=$1
shift
until grep -q 'STEP-EXIT' "$log"; do sleep 20; done
if grep -q 'STEP-EXIT rc=0' "$log" && grep -q '^HOST STOCK: yes' "$log"; then
	echo "$(date -u +%FT%TZ) $log ended cleanly; starting $1"
	exec "$K/run-host/step.sh" "$@"
fi
echo "$(date -u +%FT%TZ) not started: $(grep 'STEP-EXIT' "$log") $(grep '^HOST STOCK' "$log" | tail -1)"
