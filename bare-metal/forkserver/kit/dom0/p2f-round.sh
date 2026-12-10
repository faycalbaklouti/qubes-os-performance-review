#!/bin/bash
# One perf2fork measurement run in dom0. Prints the run record (one JSON line).
# Usage: p2f-round.sh SCENARIO ARM ROUND RUN_ID
#   SCENARIO appvm   : start p2f-app-ARM, then open the probe app right away;
#                      gives qube start time, qvm-run return and first-window time
#   SCENARIO preload : open the probe in a disposable of p2f-dvm-ARM (a paused
#                      preload is used), then wait for the refill
#   SCENARIO cold    : open the probe in a disposable of p2f-cold-ARM (no preload)
#   ARM a = stock template clone, b = patched template clone
# Raw files: $P2F_ROOT/results/RUN_ID/raw/SCENARIO-ARM-ROUND/
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/p2f-common.sh"

scenario=${1:?scenario}
arm=${2:?arm}
round=${3:?round}
run_id=${4:?run id}
case $arm in a|b) ;; *) die "arm must be a or b, not $arm" ;; esac
case $scenario in appvm|preload|cold) ;; *) die "unknown scenario $scenario" ;; esac
p2f_x_detect || die "cannot open the dom0 X display"

res=$P2F_ROOT/results/$run_id
raw=$res/raw/$scenario-$arm-$(printf '%02d' "$round")
rm -rf "$raw"
mkdir -p "$raw"
kv() { printf '%s=%s\n' "$1" "$2" >> "$raw/meta.env"; }
kv scenario "$scenario"
kv arm "$arm"
kv round "$round"
kv run_id "$run_id"
kv host "$(uname -n)"

settle() {
    sleep "$SETTLE_MIN"
    p2f_wait_idle "$raw/meta.env"
}

guest_collect() {
    if ! timeout 90 qvm-run --pass-io --no-gui --no-autostart -u root "$1" 'python3 -' \
        < "$here/p2f-guest-collect.py" > "$raw/guest.json" 2> "$raw/guest.err"; then
        log "guest collection from $1 failed (see $raw/guest.err)"
    fi
}

run_appvm() {
    local vm=$PREFIX-app-$arm t0 t1 t2 t3
    kv vm "$vm"
    p2f_ensure_halted "$vm"
    settle
    p2f_watch_start "^$vm\$" "$raw"
    t0=$EPOCHREALTIME
    qvm-start "$vm"
    t1=$EPOCHREALTIME
    t2=$EPOCHREALTIME
    qvm-run --service -- "$vm" "qubes.StartApp+$PROBE_APP"
    t3=$EPOCHREALTIME
    p2f_watch_wait
    kv t0 "$t0"
    kv t1 "$t1"
    kv t2 "$t2"
    kv t3 "$t3"
    kv win_vm "$(cat "$raw/win_vm")"
    guest_collect "$vm"
    qvm-shutdown --wait --timeout 120 "$vm" || qvm-kill "$vm" || true
}

run_dispvm() {
    local dvm=$1 kind=$2 t_req qpid win_vm
    kv dvm "$dvm"
    if [[ $kind == preload ]]; then
        python3 "$here/p2f-qwait.py" preload-ready "$dvm" --count "$PRELOAD_N" \
            --timeout "$PRELOAD_TIMEOUT" > "$raw/preload-before.json" ||
            die "preloads of $dvm not ready (see $raw/preload-before.json)"
    fi
    settle
    p2f_watch_start "$DISP_REGEX" "$raw"
    t_req=$EPOCHREALTIME
    qvm-run --dispvm="$dvm" --service -- "qubes.StartApp+$PROBE_APP" > "$raw/qvmrun.out" 2>&1 &
    qpid=$!
    p2f_watch_wait
    win_vm=$(cat "$raw/win_vm")
    kv t_req "$t_req"
    kv win_vm "$win_vm"
    if [[ -n $win_vm ]]; then
        guest_collect "$win_vm"
        qvm-kill "$win_vm" > /dev/null 2>&1 || true
    fi
    if ! timeout 120 tail --pid="$qpid" -f /dev/null; then
        kill "$qpid" 2>/dev/null || true
    fi
    wait "$qpid" 2>/dev/null || true
    if [[ $kind == preload ]]; then
        python3 "$here/p2f-qwait.py" preload-ready "$dvm" --count "$PRELOAD_N" \
            --timeout "$PRELOAD_TIMEOUT" > "$raw/refill.json" || log "refill of $dvm not finished in time"
    elif [[ -n $win_vm ]]; then
        python3 "$here/p2f-qwait.py" gone "$win_vm" --timeout 120 > "$raw/gone.json" ||
            log "disposable $win_vm still exists"
    fi
}

case $scenario in
    appvm) run_appvm ;;
    preload) run_dispvm "$PREFIX-dvm-$arm" preload ;;
    cold) run_dispvm "$PREFIX-cold-$arm" cold ;;
esac
python3 "$here/p2f-emit.py" "$raw" "$res/events.jsonl" | tee -a "$res/runs.jsonl"
