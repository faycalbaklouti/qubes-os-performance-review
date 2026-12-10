#!/bin/bash
# usage: create-qube.sh QUBE TEMPLATE LABEL MEMORY-MB VCPUS
# Creates (or restarts) the throwaway AppVM, marks it perf2bm-throwaway=1 (every other script refuses
# qubes without that mark), gives it fixed memory without balancing and no network, and waits until its
# GUI session is up (qubes-guid in dom0 and Xorg :0 in the qube).
set -euo pipefail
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
qvm-start "$QUBE"
x_session
wait_for 180 "qubes-guid for $QUBE" guid_pid "$QUBE"
wait_for 180 "Xorg :0 in $QUBE" qrun "$QUBE" 'pgrep -x Xorg'
echo "CREATE ready: $(for p in template label netvm memory maxmem vcpus virt_mode kernel; do printf '%s=%s ' "$p" "$(qvm-prefs "$QUBE" "$p")"; done)guid_pid=$(guid_pid "$QUBE")"
