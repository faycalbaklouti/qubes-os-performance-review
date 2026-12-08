#!/bin/bash
# Real-hardware check of /usr/bin/qrexec-fork-server start modes, using a
# private socket path (argv[1]) so the qube's own fork server is untouched.
# Run as: bash forkserver-start-modes.sh   (non-interactive bash, like qubes-session)
set -u
D=$(cd "$(dirname "$0")" && pwd)
FS=/usr/bin/qrexec-fork-server
SOCK=$D/fs-test.sock

sig_line() {
    awk '/^(PPid|SigIgn|SigBlk):/ {printf "%s %s  ", $1, $2}' "/proc/$1/status"
}

daemon_pid() {
    # the daemon is the process listening on our private socket path
    pgrep -f -x "$FS $SOCK" | head -1
}

cleanup() {
    local p
    for p in $(pgrep -f -x "$FS $SOCK"); do kill "$p"; done
    sleep 0.1
    rm -f "$SOCK"
}

echo "== binary: $(rpm -qf $FS 2>/dev/null)"
echo "== this shell: $(sig_line $$)"

echo "== A: foreground start (no &)"
cleanup
t0=$(date +%s%N)
"$FS" "$SOCK"
rc=$?
t1=$(date +%s%N)
echo "returned rc=$rc after $(( (t1 - t0) / 1000 )) us; socket present on return: $([ -S "$SOCK" ] && echo yes || echo no)"
p=$(daemon_pid); echo "daemon pid=$p $(sig_line "$p")"

echo "== B: foreground start while a stale socket file exists (daemon from A killed, file kept)"
for p in $(pgrep -f -x "$FS $SOCK"); do kill "$p"; done; sleep 0.1
[ -e "$SOCK" ] || python3 -c "import socket,sys; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1])" "$SOCK"
ls -l --time-style=+%T.%N "$SOCK" | awk '{print "stale:", $6, $7}'
t0=$(date +%s%N)
"$FS" "$SOCK"
rc=$?
t1=$(date +%s%N)
echo "returned rc=$rc after $(( (t1 - t0) / 1000 )) us; new socket: $(ls -l --time-style=+%T.%N "$SOCK" | awk '{print $6}')"
p=$(daemon_pid); echo "daemon pid=$p $(sig_line "$p")"

echo "== C: foreground start while a live fork server already listens on the socket"
first=$(daemon_pid)
t0=$(date +%s%N)
"$FS" "$SOCK"
rc=$?
t1=$(date +%s%N)
echo "returned rc=$rc after $(( (t1 - t0) / 1000 )) us; listeners now: $(pgrep -f -x "$FS $SOCK" | wc -l) (first pid $first still alive: $(kill -0 "$first" 2>/dev/null && echo yes || echo no))"
cleanup

echo "== D: foreground start with an unusable socket path (directory missing)"
t0=$(date +%s%N)
"$FS" "$D/no-such-dir/x.sock"
rc=$?
t1=$(date +%s%N)
echo "returned rc=$rc after $(( (t1 - t0) / 1000 )) us; leftover processes: $(pgrep -f "$D/no-such-dir" | wc -l)"

echo "== E: prototype 0004: '$FS &'"
cleanup
"$FS" "$SOCK" &
wait $!
sleep 0.1
p=$(daemon_pid); echo "daemon pid=$p $(sig_line "$p")"
cleanup

echo "== F: '( trap - INT QUIT; exec $FS ) &'"
( trap - INT QUIT; exec "$FS" "$SOCK" ) &
wait $!
sleep 0.1
p=$(daemon_pid); echo "daemon pid=$p $(sig_line "$p")"
cleanup

echo "== G: missing binary guarded by [ -x ]"
if [ -x /usr/bin/qrexec-fork-server-missing ]; then /usr/bin/qrexec-fork-server-missing; fi
echo "guard rc=$? (shell continues)"
