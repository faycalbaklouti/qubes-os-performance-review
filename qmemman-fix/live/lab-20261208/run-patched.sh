#!/bin/bash
# qmemman-fix: run the PATCHED qmemmand in place of the stock service for at most MAXDUR s WITHOUT modifying
# any dom0 file (copy of the installed qubes package in /tmp with the 2 patched files). A trap always kills it
# and starts the stock service again; a detached fail-safe starts the stock service after MAXDUR+20 s.
set -u
MAXDUR=${MAXDUR:-840}
DUR=${DUR:-300}
B=/tmp/qmm-live
P=$B/overlay
PID=
QPID=
restore() {
    trap - EXIT INT TERM HUP
    [ -n "$QPID" ] && kill -TERM "$QPID" 2>/dev/null
    [ -n "$PID" ] && kill -TERM "$PID" 2>/dev/null
    sleep 2
    [ -n "$QPID" ] && kill -KILL "$QPID" 2>/dev/null
    [ -n "$PID" ] && kill -KILL "$PID" 2>/dev/null
    systemctl start qubes-qmemman
    sleep 2
    echo "RESTORE $(date +%T): qubes-qmemman $(systemctl is-active qubes-qmemman), MainPID $(systemctl show -p MainPID --value qubes-qmemman)"
}
trap restore EXIT INT TERM HUP
mkdir -p "$B/patched"
setsid nohup bash -c "sleep $((MAXDUR + 20)); systemctl start qubes-qmemman" > /dev/null 2>&1 < /dev/null &
echo "STOP stock $(date +%T): MainPID was $(systemctl show -p MainPID --value qubes-qmemman)"
systemctl stop qubes-qmemman
PYTHONPATH=$P timeout -k 5 "$MAXDUR" python3 /usr/bin/qmemmand -f -c "$B/qmemman-info.conf" > "$B/patched/qmemmand.log" 2>&1 &
PID=$!
for i in $(seq 1 50); do [ -S /var/run/qubes/qmemman.sock ] && pgrep -P "$PID" > /dev/null && break; sleep 0.2; done
QPID=$(pgrep -P "$PID" | head -1)
echo "PATCHED $(date +%T): pid $QPID, $(tr '\0' '\n' < /proc/$QPID/environ | grep ^PYTHONPATH), cmdline: $(tr '\0' ' ' < /proc/$QPID/cmdline)"
python3 -c "import sys; sys.path.insert(0, '$P'); import qubes.qmemman.systemstate as s; print('overlay module:', s.__file__, 'MIN_SURPLUS_BALANCE_INTERVAL_S =', s.MIN_SURPLUS_BALANCE_INTERVAL_S)"
sleep 10
bash "$B/measure.sh" patched "$DUR" "$QPID"
echo "=== qvm-start of a second throwaway qube while the patched qmemmand runs"
T=$B/patched
qvm-create --class AppVM --template fedora-44-xfce --label red --property memory=400 --property maxmem=1500 pb-qmm-2 2>&1
qvm-prefs pb-qmm-2 netvm '' 2>&1
s=$(date +%s.%N); qvm-start pb-qmm-2 2>&1; rc=$?; e=$(date +%s.%N)
echo "qvm-start pb-qmm-2 rc=$rc ($(python3 -c "print(round($e-$s,1))") s, nested lab: timing not meaningful)"
qvm-check --running pb-qmm-2 2>&1
sleep 25
X=$(qvm-prefs pb-qmm-2 xid)
echo "pb-qmm-2 xid $X target $(xenstore-read /local/domain/$X/memory/target) meminfo $(xenstore-read /local/domain/$X/memory/meminfo 2>/dev/null)"
qvm-run -p --no-gui pb-qmm-2 'echo "inside pb-qmm-2: target_kb $(cat /sys/devices/system/xen_memory/xen_memory0/target_kb) current_kb $(cat /sys/devices/system/xen_memory/xen_memory0/info/current_kb)"' 2>&1
qvm-shutdown --wait --timeout 120 pb-qmm-2 2>&1; echo "shutdown rc=$?"
qvm-remove -f pb-qmm-2 2>&1; echo "remove rc=$?"
echo "patched qmemmand log: $(wc -l < $T/qmemmand.log) lines, mem-set lines $(grep -c 'mem-set domain' $T/qmemmand.log), do_balloon $(grep -c 'do_balloon(' $T/qmemmand.log), errors $(grep -ci -E 'error|exception|traceback' $T/qmemmand.log)"
exit 0
