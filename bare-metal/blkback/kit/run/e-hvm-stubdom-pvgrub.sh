#!/usr/bin/env bash
# (e) HVM qube with stubdomain start/stop, pvgrub2-pvh hand-over if available, A/B.
# Usage: kit/run/e-hvm-stubdom-pvgrub.sh <ssh-target> [--order "stock patched"] [-- t-e-hvm-pvgrub options]
set -euo pipefail
T=${1:?ssh target, e.g. root@host}
shift
order="stock patched"
if [ "${1:-}" = --order ]; then
	order=$2
	shift 2
fi
exec "$(dirname "$0")/ab.sh" "$T" e --order "$order" "$@"
