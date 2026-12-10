#!/usr/bin/env bash
# (f) dom0 memory pressure (shrinker) while idle and under I/O, A/B.
# Usage: kit/run/f-mem-pressure.sh <ssh-target> [--order "stock patched"] [-- t-f-mempressure options]
set -euo pipefail
T=${1:?ssh target, e.g. root@host}
shift
order="stock patched"
if [ "${1:-}" = --order ]; then
	order=$2
	shift 2
fi
exec "$(dirname "$0")/ab.sh" "$T" f --order "$order" "$@"
