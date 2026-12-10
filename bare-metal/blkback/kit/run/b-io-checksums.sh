#!/usr/bin/env bash
# (b) checksummed I/O in qubes, A/B.
# Usage: kit/run/b-io-checksums.sh <ssh-target> [--order "stock patched"] [-- t-b-io options, e.g. --qubes "bbtest-01 bbtest-02 bbtest-03" --mib 64]
set -euo pipefail
T=${1:?ssh target, e.g. root@host}
shift
order="stock patched"
if [ "${1:-}" = --order ]; then
	order=$2
	shift 2
fi
exec "$(dirname "$0")/ab.sh" "$T" b --order "$order" "$@"
