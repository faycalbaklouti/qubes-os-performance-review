# shellcheck shell=bash
# Shared helpers for the perf2fork controller scripts. Source it, do not run it.
#
# The controller can run on any machine that reaches dom0 over SSH. It only
# copies files and starts steps; every timestamp is taken inside dom0.

KIT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
FORK_DIR=$(dirname "$KIT_DIR")

p2f_load_config() {
    local cfg=${P2F_CONFIG:-$KIT_DIR/config.env}
    if [[ -f $cfg ]]; then
        # shellcheck source=/dev/null
        . "$cfg"
    fi
    if [[ -n ${1:-} ]]; then
        DOM0=$1
    fi
    : "${DOM0:?dom0 SSH target missing: pass it as the first argument or set DOM0 in kit/config.env}"
    SSH_OPTS=${SSH_OPTS:--o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15}
    read -r -a P2F_SSH_ARGS <<< "$SSH_OPTS"
    SSH_BIN=${SSH_BIN:-ssh}
    REMOTE_DIR=${REMOTE_DIR:-/root/perf2fork}
    SRC_TEMPLATE=${SRC_TEMPLATE:-fedora-44-xfce}
    PREFIX=${PREFIX:-p2f}
    ROUNDS=${ROUNDS:-10}
    ORDER=${ORDER:-ABAB}
    SCENARIOS=${SCENARIOS:-appvm preload cold}
    PRELOAD_N=${PRELOAD_N:-1}
    NETVM=${NETVM:-}
    VCPUS=${VCPUS:-2}
    MEMORY=${MEMORY:-400}
    MAXMEM=${MAXMEM:-4000}
    IDLE_PCT=${IDLE_PCT:-90}
    IDLE_TIMEOUT=${IDLE_TIMEOUT:-120}
    SETTLE_MIN=${SETTLE_MIN:-3}
    WINDOW_TIMEOUT=${WINDOW_TIMEOUT:-120}
    PRELOAD_TIMEOUT=${PRELOAD_TIMEOUT:-300}
    PROBE_APP=${PROBE_APP:-perf2fork-probe}
    DISP_REGEX=${DISP_REGEX:-'^disp[0-9]+$'}
    NO_TRACE=${NO_TRACE:-0}
    X_DISPLAY=${X_DISPLAY:-:0}
    X_AUTHORITY=${X_AUTHORITY:-}
    GUI_USER=${GUI_USER:-}
    BUILD_DIR=${BUILD_DIR:-$FORK_DIR/build}
    RESULTS_DIR=${RESULTS_DIR:-$FORK_DIR/results}
    P2F_RD=$(printf '%q' "$REMOTE_DIR")
    case $ORDER in ABAB|ABBA) ;; *) p2f_die "ORDER must be ABAB or ABBA" ;; esac
    case $REMOTE_DIR in /*/perf2fork*) ;; *) p2f_die "REMOTE_DIR must be an absolute path ending in perf2fork*" ;; esac
}

p2f_die() {
    echo "p2f: ERROR: $*" >&2
    exit 1
}

# Run a command string in dom0.
d0() {
    "$SSH_BIN" "${P2F_SSH_ARGS[@]}" "$DOM0" "$@"
}

# Write the dom0-side configuration consumed by dom0/p2f-common.sh.
p2f_write_env() {
    local f=$1 v
    {
        for v in PREFIX SRC_TEMPLATE PRELOAD_N NETVM VCPUS MEMORY MAXMEM IDLE_PCT \
                 IDLE_TIMEOUT SETTLE_MIN WINDOW_TIMEOUT PRELOAD_TIMEOUT PROBE_APP \
                 DISP_REGEX NO_TRACE X_DISPLAY X_AUTHORITY GUI_USER; do
            printf '%s=%q\n' "$v" "${!v}"
        done
    } > "$f"
}

p2f_push() {
    local stage d
    [[ -f $BUILD_DIR/version.env ]] || p2f_die "missing $BUILD_DIR/version.env (build the overlay first)"
    stage=$(mktemp -d "${TMPDIR:-/tmp}/p2f-push.XXXXXX")
    cp -r "$KIT_DIR/dom0" "$KIT_DIR/guest" "$stage/"
    mkdir "$stage/overlay"
    for d in "$BUILD_DIR"/overlay*/; do
        d=${d%/}
        [[ -d $d/stock && -d $d/patched ]] || continue
        cp -r "$d" "$stage/overlay/"
    done
    cp "$BUILD_DIR/version.env" "$stage/overlay/version.env"
    p2f_write_env "$stage/p2f.env"
    touch "$stage/.p2f-kit"
    tar -C "$stage" -czf - . | d0 "mkdir -p $P2F_RD && tar -C $P2F_RD -xzf -"
    rm -rf "$stage"
}

p2f_have_run() {
    python3 - "$@" <<'EOF'
import json, sys
path, scenario, arm, rnd = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
try:
    with open(path) as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get('scenario') == scenario and r.get('arm') == arm and r.get('round') == rnd:
                sys.exit(0)
except OSError:
    pass
sys.exit(1)
EOF
}
