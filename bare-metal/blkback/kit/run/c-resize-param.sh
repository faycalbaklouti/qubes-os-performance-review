#!/usr/bin/env bash
# (c) parameter writes and online qvm-volume resize while the rings idle, A/B.
# Usage: kit/run/c-resize-param.sh <ssh-target> [--order "stock patched"] [-- t-c-resize-param options]
set -euo pipefail
T=${1:?ssh target, e.g. root@host}
shift
order="stock patched"
if [ "${1:-}" = --order ]; then
	order=$2
	shift 2
fi
exec "$(dirname "$0")/ab.sh" "$T" c --order "$order" "$@"
