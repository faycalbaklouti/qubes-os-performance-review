#!/bin/bash
# usage: destroy-qube.sh QUBE      (only qubes marked perf2bm-throwaway=1)
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
QUBE=$1
if ! qvm-check -q "$QUBE" 2> /dev/null; then
    echo "DESTROYED $QUBE (did not exist)"
    exit 0
fi
require_throwaway "$QUBE"
if qvm-check -q --running "$QUBE" 2> /dev/null; then
    qvm-shutdown --wait --timeout 120 "$QUBE" || qvm-kill "$QUBE"
fi
qvm-remove -f "$QUBE"
if qvm-check -q "$QUBE" 2> /dev/null; then die "$QUBE still exists"; fi
echo "DESTROYED $QUBE"
