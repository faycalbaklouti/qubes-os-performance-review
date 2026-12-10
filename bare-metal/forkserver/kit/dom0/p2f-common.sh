# shellcheck shell=bash
# Helpers for the dom0-side perf2fork scripts (sourced). Reads $P2F_ROOT/p2f.env,
# written by the controller (kit/lib.sh p2f_write_env).

P2F_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# shellcheck source=/dev/null
. "$P2F_ROOT/p2f.env"
P2F_TAG=perf2fork

die() {
    echo "p2f: ERROR: $*" >&2
    exit 1
}

log() {
    printf '%s p2f: %s\n' "$(date -u +%H:%M:%S)" "$*" >&2
}

p2f_cleanup() {
    if [[ -n ${P2F_WATCH_PID:-} ]]; then
        kill "$P2F_WATCH_PID" 2>/dev/null || true
    fi
}
trap p2f_cleanup EXIT

# Finds DISPLAY/XAUTHORITY that open the logged-in dom0 desktop; cached in x.env.
p2f_x_detect() {
    local cand
    local -a cands=()
    if [[ -f $P2F_ROOT/x.env ]]; then
        # shellcheck source=/dev/null
        . "$P2F_ROOT/x.env"
        export DISPLAY XAUTHORITY
        if python3 "$P2F_ROOT/dom0/p2f-xwatch.py" --check >/dev/null 2>&1; then
            return 0
        fi
    fi
    DISPLAY=${X_DISPLAY:-:0}
    GUI_USER=${GUI_USER:-$(ps -o user= -C xfce4-session 2>/dev/null | head -n1 || true)}
    if [[ -n ${X_AUTHORITY:-} ]]; then
        cands+=("$X_AUTHORITY")
    fi
    if [[ -n $GUI_USER ]]; then
        cands+=("/home/$GUI_USER/.Xauthority")
    fi
    cands+=(/run/lightdm/root/:0 /var/run/lightdm/root/:0)
    for cand in "${cands[@]}"; do
        [[ -r $cand ]] || continue
        if DISPLAY=$DISPLAY XAUTHORITY=$cand python3 "$P2F_ROOT/dom0/p2f-xwatch.py" --check >/dev/null 2>&1; then
            XAUTHORITY=$cand
            export DISPLAY XAUTHORITY
            printf 'DISPLAY=%q\nXAUTHORITY=%q\nGUI_USER=%q\n' "$DISPLAY" "$XAUTHORITY" "$GUI_USER" > "$P2F_ROOT/x.env"
            return 0
        fi
    done
    return 1
}

p2f_tag() {
    qvm-tags "$1" add "$P2F_TAG" > /dev/null
}

p2f_is_ours() {
    qvm-check --quiet "$1" 2>/dev/null && qvm-tags "$1" list 2>/dev/null | grep -x "$P2F_TAG" > /dev/null
}

p2f_running() {
    qvm-check --quiet --running "$1" 2>/dev/null || qvm-check --quiet --paused "$1" 2>/dev/null
}

p2f_ensure_halted() {
    if p2f_running "$1"; then
        qvm-shutdown --wait --timeout 120 "$1" || qvm-kill "$1" || true
    fi
}

p2f_busy_seconds() {
    xl list | awk 'NR > 1 { s += $NF } END { printf "%.1f\n", s }'
}

# Waits until the whole host (all domains, from xl list CPU time) is idle:
# busy <= 100-IDLE_PCT % in two consecutive 1 s windows, or IDLE_TIMEOUT.
# Appends idle_wait_s, host_busy_pct and idle_timed_out lines to file $1.
p2f_wait_idle() {
    local out=$1 start=$EPOCHREALTIME ok=0 timed_out=0 s1 s2 t1 t2 ncpu busy
    ncpu=$(xl info | awk '/^nr_cpus/ { print $3 }')
    s1=$(p2f_busy_seconds)
    t1=$EPOCHREALTIME
    while :; do
        sleep 1
        s2=$(p2f_busy_seconds)
        t2=$EPOCHREALTIME
        busy=$(awk -v a="$s1" -v b="$s2" -v t1="$t1" -v t2="$t2" -v n="$ncpu" \
            'BEGIN { printf "%.1f", (b - a) * 100 / ((t2 - t1) * n) }')
        s1=$s2
        t1=$t2
        if awk -v b="$busy" -v lim="$((100 - IDLE_PCT))" 'BEGIN { exit !(b <= lim) }'; then
            ok=$((ok + 1))
        else
            ok=0
        fi
        if ((ok >= 2)); then
            break
        fi
        if awk -v a="$start" -v b="$t2" -v lim="$IDLE_TIMEOUT" 'BEGIN { exit !(b - a >= lim) }'; then
            timed_out=1
            break
        fi
    done
    printf 'idle_wait_s=%s\nhost_busy_pct=%s\nidle_timed_out=%s\n' \
        "$(awk -v a="$start" -v b="$t2" 'BEGIN { printf "%.2f", b - a }')" "$busy" "$timed_out" >> "$out"
}

# Arms the X11 window watcher for qube names matching $1 and returns once it is
# listening; its JSON lines go to $2/xwatch.jsonl.
p2f_watch_start() {
    local line=""
    P2F_WATCH_DIR=$2
    rm -f "$P2F_WATCH_DIR/xwatch.fifo"
    mkfifo "$P2F_WATCH_DIR/xwatch.fifo"
    python3 "$P2F_ROOT/dom0/p2f-xwatch.py" --vm-regex "$1" --timeout "$WINDOW_TIMEOUT" \
        > "$P2F_WATCH_DIR/xwatch.fifo" 2> "$P2F_WATCH_DIR/xwatch.err" &
    P2F_WATCH_PID=$!
    exec {P2F_WATCH_FD}< "$P2F_WATCH_DIR/xwatch.fifo"
    if ! read -r -t 15 line <&"$P2F_WATCH_FD" || [[ $line != *'"ready"'* ]]; then
        die "window watcher did not start: ${line:-no output} (see $P2F_WATCH_DIR/xwatch.err)"
    fi
    printf '%s\n' "$line" >> "$P2F_WATCH_DIR/xwatch.jsonl"
}

# Waits for the watcher result and writes the matched qube name (empty on
# timeout) to $P2F_WATCH_DIR/win_vm.
p2f_watch_wait() {
    local line="" vm=""
    if read -r -t "$((WINDOW_TIMEOUT + 15))" line <&"$P2F_WATCH_FD"; then
        printf '%s\n' "$line" >> "$P2F_WATCH_DIR/xwatch.jsonl"
    fi
    exec {P2F_WATCH_FD}<&-
    wait "$P2F_WATCH_PID" 2>/dev/null || true
    P2F_WATCH_PID=""
    rm -f "$P2F_WATCH_DIR/xwatch.fifo"
    if [[ $line == *'"event": "map"'* ]]; then
        vm=$(python3 -c 'import json, sys; print(json.loads(sys.argv[1])["vm"])' "$line")
    fi
    printf '%s\n' "$vm" > "$P2F_WATCH_DIR/win_vm"
}
