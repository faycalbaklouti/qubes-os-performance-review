# shellcheck shell=bash disable=SC2034
# Sourced by the qube-side scripts (run as root in the throwaway qube).
D=/tmp/perf2bm
Q=$D/qube
R=$D/run
DRV=/usr/lib64/xorg/modules/drivers/dummyqbs_drv.so
XUSER=${XUSER:-user}
mkdir -p "$R"
chmod 755 "$D" "$R"

as_user() {
    local dpy=$1
    shift
    runuser -u "$XUSER" -- env DISPLAY="$dpy" NO_AT_BRIDGE=1 "$@"
}

as_user_bg() {
    local dpy=$1 log=$2
    shift 2
    setsid runuser -u "$XUSER" -- env DISPLAY="$dpy" NO_AT_BRIDGE=1 "$@" > "$log" 2>&1 < /dev/null &
}

xorg_pid() {
    python3 "$Q/xorgpid.py" "$1"
}

display_up() {
    as_user "$1" python3 -c 'import ctypes, sys
x = ctypes.CDLL("libX11.so.6"); x.XOpenDisplay.restype = ctypes.c_void_p
sys.exit(0 if x.XOpenDisplay(None) else 1)' 2> /dev/null
}

wait_for() {
    local seconds=$1 what=$2 end
    shift 2
    end=$((SECONDS + seconds))
    until "$@"; do
        if [ "$SECONDS" -ge "$end" ]; then
            echo "TIMEOUT waiting ${seconds}s for $what" >&2
            return 1
        fi
        sleep 1
    done
}
