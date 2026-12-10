#!/usr/bin/env bash
# Usage: kit/run/ab.sh <ssh-target> <test a-h> [--order "stock patched"] [-- test args]
# Push, preflight, then for each variant in --order: swap and run the test.
# dom0 is restored to stock on exit, also after a failure or Ctrl-C.
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd)
B=$H/../bin/bbkit
T=${1:?ssh target, e.g. root@host}
t=${2:?test letter a-h}
shift 2
ORDER="stock patched"
if [ "${1:-}" = --order ]; then
	ORDER=$2
	shift 2
fi
[ "${1:-}" = -- ] && shift
"$B" "$T" push
"$B" "$T" preflight
trap '"$B" "$T" restore' EXIT
n=0
rc=0
for v in $ORDER; do
	n=$((n + 1))
	"$B" "$T" swap "$v"
	"$B" "$T" run "$t" --label "$v-$n" "$@" || rc=1
done
python3 "$H/../../analysis/abtable.py" "${RESULTS:-$H/../../results/${T#*@}}" || true
exit "$rc"
