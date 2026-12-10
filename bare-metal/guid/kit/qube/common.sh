# shellcheck shell=bash disable=SC2034
# Sourced by the qube-side scripts of the guid kit (run as root in the throwaway qube).
QQ=/tmp/perf2bm-guid-q
R=$QQ/run
XUSER=${XUSER:-user}
mkdir -p "$R"
chmod 755 "$QQ" "$R"

as_user() {
    runuser -u "$XUSER" -- env DISPLAY=:0 NO_AT_BRIDGE=1 "$@"
}

as_user_bg() {
    local log=$1
    shift
    setsid runuser -u "$XUSER" -- env DISPLAY=:0 NO_AT_BRIDGE=1 "$@" > "$log" 2>&1 < /dev/null &
}

display_up() {
    as_user python3 -c 'import ctypes, sys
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
        sleep 0.5
    done
}
