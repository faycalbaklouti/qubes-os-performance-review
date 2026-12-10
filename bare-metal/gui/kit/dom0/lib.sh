# shellcheck shell=bash disable=SC2034
# Sourced by the dom0-side scripts (run as root in dom0).
D0=/tmp/perf2bm-d0
QQ=/tmp/perf2bm/qube
XUSER=${XUSER:-user}
mkdir -p "$D0/out"

die() {
    echo "ERROR: $*" >&2
    exit 1
}

qrun() {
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

wait_for() {
    local seconds=$1 what=$2 end
    shift 2
    end=$((SECONDS + seconds))
    until "$@"; do
        [ "$SECONDS" -lt "$end" ] || die "timeout after ${seconds}s waiting for $what"
        sleep 1
    done
}

x_session() {
    local pid
    pid=$(pgrep -o -u "$XUSER" -x xfce4-session || true)
    [ -n "$pid" ] || die "no xfce4-session of $XUSER in dom0: is the lightdm autologin session running?"
    XDISPLAY=$(tr '\0' '\n' < "/proc/$pid/environ" | sed -n 's/^DISPLAY=//p')
    XAUTH=$(tr '\0' '\n' < "/proc/$pid/environ" | sed -n 's/^XAUTHORITY=//p')
    XDISPLAY=${XDISPLAY:-:0}
    XAUTH=${XAUTH:-/home/$XUSER/.Xauthority}
}

xrun() {
    runuser -u "$XUSER" -- env DISPLAY="$XDISPLAY" XAUTHORITY="$XAUTH" "$@"
}

guid_pid() {
    local p
    for p in $(pgrep -u "$XUSER" -x qubes-guid || true); do
        if tr '\0' ' ' < "/proc/$p/cmdline" | grep -q -- " -N $1 "; then
            echo "$p"
            return 0
        fi
    done
    return 1
}

has_xlib() {
    xrun python3 -c 'import Xlib' 2> /dev/null
}
