#!/usr/bin/env bash
# (a) idle wake-ups per ring and C-state residency, A/B interleaved.
# Usage: kit/run/a-idle-wakeups.sh <ssh-target> [--order "stock patched stock patched"] [-- t-a-idle options, e.g. --qubes 20 --quad 1 --vcpus 1 --windows 5]
set -euo pipefail
T=${1:?ssh target, e.g. root@host}
shift
order="stock patched stock patched"
if [ "${1:-}" = --order ]; then
	order=$2
	shift 2
fi
exec "$(dirname "$0")/ab.sh" "$T" a --order "$order" "$@"
