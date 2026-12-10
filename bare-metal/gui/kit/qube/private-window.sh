#!/bin/bash
# usage: private-window.sh stock|patched|installed WORKLOAD SECONDS WARMUP
# One measurement window with the lab method (impl/gui/live/ab.sh): a second, private Xorg :1 built from
# this qube's xorg-qubes.conf without input devices, the chosen driver from its own module path, the
# lab's redirect.py keeping top-level windows composite-redirected, the workload, then abmeas.py.
# The qube's own GUI session (:0) keeps the installed driver.
# One change from the lab: the config keeps Load "glamoregl". Drivers built with Fedora's flags (the
# shipped one too) are linked with -z now and fail to load without glamor's symbols; the lab's own builds
# were not. glamor is still not initialised, because the qube has no /dev/dri/renderD128.
set -euo pipefail
. /tmp/perf2bm/qube/common.sh
VARIANT=$1
WL=$2
DUR=$3
WARMUP=$4
XORG_CMD=${XORG_CMD:-/usr/libexec/Xorg}
XORG_VT_ARGS=${XORG_VT_ARGS:--sharevts -novtswitch vt07}
P=$R/private
mkdir -p "$P"
"$Q/workload.sh" stopall
sed -e '/^Section "InputDevice"/,/^EndSection/d' -e '/InputDevice/d' /etc/X11/xorg-qubes.conf > "$P/xorg-ab.conf"
printf 'Section "ServerFlags"\n        Option "AutoAddDevices" "false"\nEndSection\n' >> "$P/xorg-ab.conf"
case $VARIANT in
    installed) MP=/usr/lib64/xorg/modules EXPECTED=$DRV ;;
    stock | patched)
        mkdir -p "$P/mod_$VARIANT/drivers"
        cp "$D/drivers/dummyqbs_drv.$VARIANT.so" "$P/mod_$VARIANT/drivers/dummyqbs_drv.so"
        MP=$P/mod_$VARIANT,/usr/lib64/xorg/modules
        EXPECTED=$D/drivers/dummyqbs_drv.$VARIANT.so
        ;;
    *) echo "unknown variant $VARIANT" >&2; exit 2 ;;
esac
if old=$(xorg_pid :1); then kill "$old"; wait_for 30 "old Xorg :1 to exit" bash -c "! kill -0 $old 2> /dev/null"; fi
LOG=$P/Xorg.1.$VARIANT.$(date +%s).log
# shellcheck disable=SC2086 # XORG_CMD and XORG_VT_ARGS are word lists
$XORG_CMD :1 -config "$P/xorg-ab.conf" -modulepath "$MP" -logfile "$LOG" -nolisten tcp -noreset \
    $XORG_VT_ARGS > "$P/Xorg.1.stdout" 2>&1 &
XP=$!
teardown() {
    "$Q/workload.sh" stop "$WL" || true
    pkill -u "$XUSER" -f "$Q/redirect.py" || true
    kill "$XP" 2> /dev/null || true
    wait_for 20 "Xorg :1 to exit" bash -c "! kill -0 $XP 2> /dev/null" || kill -9 "$XP" 2> /dev/null || true
}
trap teardown EXIT
wait_for 90 "Xorg :1" display_up :1
echo "XORG1 pid=$XP log=$LOG driver_load_lines=$(grep -c 'dummyqbs_drv\.so' "$LOG" || true) EE_lines=$(grep -c '(EE)' "$LOG" || true)"
"$Q/loaded-driver.sh" "$XP" "$EXPECTED"
as_user_bg :1 "$P/redirect.log" python3 "$Q/redirect.py"
sleep 3
"$Q/workload.sh" start "$WL" :1
sleep "$WARMUP"
"$Q/measure.sh" "$XP" "$DUR" "$VARIANT" "$WL" :1
