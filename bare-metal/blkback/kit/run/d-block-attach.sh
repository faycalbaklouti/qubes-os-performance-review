#!/usr/bin/env bash
# (d) qvm-block attach/detach cycles with verified I/O, A/B.
# Usage: kit/run/d-block-attach.sh <ssh-target> [--order "stock patched"] [-- t-d-block options, e.g. --cycles 10]
set -euo pipefail
T=${1:?ssh target, e.g. root@host}
shift
order="stock patched"
if [ "${1:-}" = --order ]; then
	order=$2
	shift 2
fi
exec "$(dirname "$0")/ab.sh" "$T" d --order "$order" "$@"
