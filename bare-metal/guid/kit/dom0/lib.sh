# shellcheck shell=bash disable=SC2034
# Sourced by the dom0-side scripts of the guid kit (run as root in dom0).
D0=/tmp/perf2bm-guid
OUTD=$D0/out
QQ=/tmp/perf2bm-guid-q
BINDIR=/run/perf2bm-guid
XUSER=${XUSER:-user}
mkdir -p "$OUTD"

die() {
    echo "ERROR: $*" >&2
    exit 1
}

log() {
    echo "[$(date -u +%H:%M:%S)] $*"
}

qrun() {
    local q=$1
    shift
    qvm-run -p --no-gui -u root "$q" "$*" < /dev/null
}

qrun_stdin() {
    local q=$1
    shift
    qvm-run -p --no-gui -u root "$q" "$*"
}

is_throwaway() {
    [ "$(qvm-features "$1" perf2bm-throwaway 2> /dev/null || true)" = 1 ]
}

require_throwaway() {
    is_throwaway "$1" || die "$1 is not marked as a perf2bm throwaway qube (qvm-features $1 perf2bm-throwaway != 1); refusing to touch it"
}

gui_feature_off() {
    qvm-features "$1" | awk '$1 == "gui" {found = 1; value = $2} END {exit !(found && value == "")}'
}

wait_for() {
    local seconds=$1 what=$2 end
    shift 2
    end=$((SECONDS + seconds))
    until "$@"; do
        [ "$SECONDS" -lt "$end" ] || die "timeout after ${seconds}s waiting for $what"
        sleep 1
    done
}

watcher_pid() {
    pgrep -o -u "$XUSER" -f 'qvm-start-daemon .*--watch' || true
}

x_session() {
    local pid
    pid=$(watcher_pid)
    [ -n "$pid" ] || pid=$(pgrep -o -u "$XUSER" -x xfce4-session || true)
    [ -n "$pid" ] || die "neither qvm-start-daemon --watch nor xfce4-session of $XUSER runs in dom0"
    XENVPID=$pid
    XDISPLAY=$(tr '\0' '\n' < "/proc/$pid/environ" | sed -n 's/^DISPLAY=//p')
    XAUTH=$(tr '\0' '\n' < "/proc/$pid/environ" | sed -n 's/^XAUTHORITY=//p')
    XBUS=$(tr '\0' '\n' < "/proc/$pid/environ" | sed -n 's/^DBUS_SESSION_BUS_ADDRESS=//p')
    XDISPLAY=${XDISPLAY:-:0}
    XAUTH=${XAUTH:-/home/$XUSER/.Xauthority}
}

xrun() {
    runuser -u "$XUSER" -- env DISPLAY="$XDISPLAY" XAUTHORITY="$XAUTH" "$@"
}

xdbus() {
    local uid
    uid=$(id -u "$XUSER")
    runuser -u "$XUSER" -- env DISPLAY="$XDISPLAY" XAUTHORITY="$XAUTH" XDG_RUNTIME_DIR="/run/user/$uid" \
        DBUS_SESSION_BUS_ADDRESS="${XBUS:-unix:path=/run/user/$uid/bus}" "$@"
}

qube_xid() {
    qvm-prefs "$1" xid
}

guid_pid_of_xid() {
    local f=/run/qubes/guid-running.$1
    [ -s "$f" ] && head -1 "$f"
}

irqs_named() {
    awk -v n="$1" '$NF == n {sub(":", "", $1); print $1}' "${2:-/proc/interrupts}" | sort -n
}

arm_of_pid() {
    local exe=/proc/$1/exe m
    m=$(grep -a -o 'PERF2GUID-ARM=[a-z]*' "$exe" 2> /dev/null | head -1 || true)
    if [ -n "$m" ]; then
        echo "${m#PERF2GUID-ARM=}"
    elif [ "$(sha256sum < "$exe" 2> /dev/null | cut -c1-64)" = "$(sha256sum < /usr/bin/qubes-guid | cut -c1-64)" ]; then
        echo distro
    else
        echo unknown
    fi
}

poll_for() {
    local seconds=$1 end
    shift
    end=$((SECONDS + seconds))
    until "$@"; do
        [ "$SECONDS" -lt "$end" ] || return 1
        sleep 0.5
    done
}

jget() {
    python3 -c 'import json, sys
v = json.load(sys.stdin)
for k in sys.argv[1:]:
    v = v[int(k)] if isinstance(v, list) else v.get(k)
print(v)' "$@"
}

qpush() {
    tar -C "$D0/qube" -cf - . | qrun_stdin "$1" "rm -rf $QQ && mkdir -p $QQ && tar -C $QQ -xf - && chmod -R a+rX $QQ"
}

start_fresh() {
    local q=$1 xid
    gui_feature_off "$q" || die "the gui feature of $q is not off: the watcher would start the stock daemon"
    if qvm-check -q --running "$q" 2> /dev/null; then qvm-shutdown --wait --timeout 120 "$q"; fi
    qvm-start "$q"
    xid=$(qube_xid "$q")
    sleep 5
    [ ! -e "/run/qubes/guid-running.$xid" ] || die "a qubes-guid started for $q although its gui feature is off (pid $(guid_pid_of_xid "$xid"))"
    echo "$xid"
}

kit_guid_pids() {
    local p
    for p in $(pgrep -x qubes-guid || true); do
        if grep -q " /usr/bin/qubes-guid " "/proc/$p/mountinfo" 2> /dev/null || grep -a -q 'PERF2GUID-ARM=' "/proc/$p/exe" 2> /dev/null; then
            echo "$p"
        fi
    done
}
