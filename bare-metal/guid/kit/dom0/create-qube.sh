#!/bin/bash
# usage: create-qube.sh QUBE TEMPLATE LABEL MEMORY-MB VCPUS
# Creates (or reuses) the throwaway AppVM, marks it perf2bm-throwaway=1 (every other script refuses qubes
# without that mark), gives it fixed memory without balancing and no network. It stays halted and keeps the
# default gui feature: capture.sh needs one start with the stock daemon first.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
QUBE=$1
TEMPLATE=$2
LABEL=$3
MEM=$4
VCPUS=$5
if qvm-check -q "$QUBE" 2> /dev/null; then
    require_throwaway "$QUBE"
    echo "CREATE reusing throwaway qube $QUBE"
    if qvm-check -q --running "$QUBE" 2> /dev/null; then qvm-shutdown --wait --timeout 120 "$QUBE"; fi
else
    qvm-create --class AppVM --template "$TEMPLATE" --label "$LABEL" "$QUBE"
    qvm-features "$QUBE" perf2bm-throwaway 1
    echo "CREATE created $QUBE from $TEMPLATE"
fi
qvm-prefs "$QUBE" netvm ''
qvm-prefs "$QUBE" memory "$MEM"
qvm-prefs "$QUBE" maxmem 0
qvm-prefs "$QUBE" vcpus "$VCPUS"
echo "CREATE ready: $(for p in template label netvm memory maxmem vcpus virt_mode kernel guivm audiovm; do printf '%s=%s ' "$p" "$(qvm-prefs "$QUBE" "$p")"; done)"
echo "CREATE features: $(qvm-features "$QUBE" | tr -s ' ' | tr '\n' ';')"
