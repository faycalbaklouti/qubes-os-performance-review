#!/bin/bash
# usage: capture.sh QUBE OUTDIR
# Starts QUBE once the normal way (gui feature unset, so the session's qvm-start-daemon starts the shipped
# qubes-guid) and records what that daemon got: argv, its -C config file, environment, credentials, cgroup,
# executable and event-channel IRQ. Then shuts the qube down and sets gui='' so the kit's own starts get no
# stock daemon: qvm-start has no --no-guid in core-admin-client 4.3.36, and qvm-start-daemon skips qubes whose
# gui feature is false. In the qube that feature only makes qubes.WaitForSession return at once.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
QUBE=$1
OUT=$2
require_throwaway "$QUBE"
mkdir -p "$OUT"
x_session
WPID=$(watcher_pid)
[ -n "$WPID" ] || die "qvm-start-daemon --watch is not running in the desktop session"
if gui_feature_off "$QUBE"; then qvm-features --unset "$QUBE" gui; fi
if qvm-check -q --running "$QUBE" 2> /dev/null; then qvm-shutdown --wait --timeout 120 "$QUBE"; fi
before=$(irqs_named evtchn:qubes-guid)
qvm-start "$QUBE"
xid=$(qube_xid "$QUBE")
wait_for 120 "the stock qubes-guid of $QUBE (xid $xid)" test -s "/run/qubes/guid-running.$xid"
pid=$(guid_pid_of_xid "$xid")
sleep 5
echo "$xid" > "$OUT/stock-xid.txt"
tr '\0' '\n' < "/proc/$pid/cmdline" > "$OUT/stock-argv.txt"
cp "/run/qubes/guid-conf.$xid" "$OUT/stock-guid-conf.txt"
tr '\0' '\n' < "/proc/$pid/environ" | sort > "$OUT/stock-environ.txt"
tr '\0' '\n' < "/proc/$WPID/environ" | sort > "$OUT/watcher-environ.txt"
grep -E '^(Uid|Gid|Groups|CapEff|NoNewPrivs):' "/proc/$pid/status" > "$OUT/stock-creds.txt"
new=$(comm -13 <(echo "$before") <(irqs_named evtchn:qubes-guid) | tr '\n' ' ')
{
    echo "CAPTURE qube=$QUBE xid=$xid pid=$pid date=$(date -u +%FT%TZ)"
    echo "EXE $(readlink "/proc/$pid/exe") sha256=$(sha256sum < "/proc/$pid/exe" | cut -c1-64) arm=$(arm_of_pid "$pid")"
    echo "ARGV $(tr '\n' ' ' < "$OUT/stock-argv.txt")"
    echo "CONF $(tr '\n' ' ' < "$OUT/stock-guid-conf.txt" | tr -s ' ')"
    echo "ENV the daemon's environment equals the watcher's: $(cmp -s "$OUT/stock-environ.txt" "$OUT/watcher-environ.txt" && echo yes || echo NO)"
    echo "CREDS $(tr '\n' ' ' < "$OUT/stock-creds.txt" | tr -s '\t ' ' ')"
    echo "CGROUP daemon=$(awk -F: '$1 == "0" {print $3}' "/proc/$pid/cgroup") watcher=$(awk -F: '$1 == "0" {print $3}' "/proc/$WPID/cgroup")"
    echo "CWD $(readlink "/proc/$pid/cwd")"
    echo "WATCHER pid=$WPID argv=$(tr '\0' ' ' < "/proc/$WPID/cmdline")"
    echo "IRQ new evtchn:qubes-guid lines: ${new:-none}"
    for i in $new; do grep -E "^ *$i:" /proc/interrupts | tr -s ' ' | sed 's/^/IRQLINE /'; done
    echo "MOUNT /usr/bin/qubes-guid in the daemon's namespace: $(grep -c ' /usr/bin/qubes-guid ' "/proc/$pid/mountinfo" || true) bind mounts (0 = stock)"
} | tee "$OUT/stock-capture.txt"
qvm-shutdown --wait --timeout 120 "$QUBE"
wait_for 60 "the stock qubes-guid (pid $pid) to exit" bash -c "! kill -0 $pid 2> /dev/null"
cp "/var/log/qubes/guid.$QUBE.log" "$OUT/stock-guid.log" 2> /dev/null || echo "no guid log for $QUBE"
qvm-features "$QUBE" gui ''
echo "CAPTURE done; the stock daemon exited after shutdown; gui feature now off: $(gui_feature_off "$QUBE" && echo yes || echo NO)" | tee -a "$OUT/stock-capture.txt"
