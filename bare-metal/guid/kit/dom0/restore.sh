#!/bin/bash
# usage: restore.sh QUBE OUTDIR
# Puts dom0 back to stock and prints the proof: stops kit qubes-guid processes, removes the uprobes, puts the screen
# saver back as found, removes the throwaway qube, the tmpfs with the kit binaries, leftover runtime files of the
# throwaway qube's domain IDs and its logs (copied to OUTDIR/restore/logs first). The kit directory /tmp/perf2bm-guid
# is removed by `guid-ab.sh cleanup` after the results are collected.
set -uo pipefail
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
QUBE=$1
OUT=$2
mkdir -p "$OUT/restore/logs"
echo "== restore $(date -u +%FT%TZ)"
for p in $(kit_guid_pids); do
    echo "stopping kit qubes-guid pid $p (arm $(arm_of_pid "$p"), $(tr '\0' ' ' < "/proc/$p/cmdline" | cut -c1-120))"
    kill -TERM "$p" 2> /dev/null || true
done
sleep 2
for p in $(kit_guid_pids); do
    echo "killing kit qubes-guid pid $p"
    kill -KILL "$p" 2> /dev/null || true
done
bash "$D0/uprobes.sh" teardown 2>&1
bash "$D0/screensaver.sh" restore 2>&1 | grep -E '^(RESTORED|RESTORE|query|ROOTCOLOURS|xset)' || true
xids=$(cat "$OUTD"/*/launch-*.env "$OUTD"/capture/stock-xid.txt 2> /dev/null | sed -n 's/^XID=//p; /^[0-9][0-9]*$/p' | sort -un | tr '\n' ' ')
echo "domain IDs the throwaway qube had: ${xids:-none}"
if qvm-check -q "$QUBE" 2> /dev/null; then
    if is_throwaway "$QUBE"; then
        bash "$D0/destroy-qube.sh" "$QUBE"
    else
        echo "NOT REMOVED: $QUBE exists but is not marked perf2bm-throwaway"
    fi
else
    echo "qube $QUBE does not exist"
fi
running=$(xl list | awk 'NR > 1 {print $2}' | tr '\n' ' ')
for x in $xids; do
    case " $running " in *" $x "*) echo "domain $x runs again (reused ID): its runtime files stay"; continue ;; esac
    for f in "/run/qubes/guid-conf.$x" "/run/qubes/guid-running.$x" "/run/qubes/guid-booting.$x"; do
        if [ -e "$f" ]; then
            echo "removing leftover $f"
            rm -f "$f"
        fi
    done
done
for f in /var/log/qubes/*."$QUBE".log* /var/log/qubes/*."$QUBE"-*.log*; do
    [ -e "$f" ] || continue
    cp -a "$f" "$OUT/restore/logs/"
    rm -f "$f"
    echo "log of the throwaway qube moved to the results: $f"
done
bash "$D0/install-bins.sh" remove 2>&1
echo "== proof $(date -u +%FT%TZ)"
echo "qvm-ls:"
qvm-ls 2>&1 | grep -v '^please wait' | sed 's/^/  /'
echo "running domains: $(qvm-ls --running --raw-list 2> /dev/null | tr '\n' ' ')"
echo "throwaway qube $QUBE: $(qvm-check -q "$QUBE" 2> /dev/null && echo STILL-EXISTS || echo removed)"
for p in $(pgrep -x qubes-guid || true); do
    echo "qubes-guid pid $p: arm=$(arm_of_pid "$p") namespace binds on /usr/bin/qubes-guid=$(grep -c ' /usr/bin/qubes-guid ' "/proc/$p/mountinfo")"
done
echo "kit qubes-guid processes: $(kit_guid_pids | wc -w)"
echo "$BINDIR: $(mountpoint -q "$BINDIR" 2> /dev/null && echo MOUNTED || echo 'not mounted'), $([ -e "$BINDIR" ] && echo EXISTS || echo 'absent')"
T=/sys/kernel/tracing
[ -d "$T/events" ] || T=/sys/kernel/debug/tracing
echo "uprobes of the kit: $(grep -c '^[pr]:perf2bmguid/' "$T/uprobe_events" 2> /dev/null || true); tracing instance: $([ -d "$T/instances/perf2bmguid" ] && echo PRESENT || echo absent)"
want=$(rpm -q --qf '[%{FILEDIGESTS} %{FILENAMES}\n]' qubes-gui-daemon | awk '$2 == "/usr/bin/qubes-guid" {print $1}')
echo "/usr/bin/qubes-guid sha256 $(sha256sum < /usr/bin/qubes-guid | cut -c1-64) $([ "$(sha256sum < /usr/bin/qubes-guid | cut -c1-64)" = "$want" ] && echo '= RPM digest' || echo '!= RPM digest')"
echo "rpm -V qubes-gui-daemon: $(rpm -V qubes-gui-daemon 2>&1 | tr '\n' ';')(rc=${PIPESTATUS[0]})"
echo "bind mounts on /usr/bin/qubes-guid in dom0's namespace: $(grep -c ' /usr/bin/qubes-guid ' /proc/1/mountinfo)"
w0=$(sed -n 's/^WATCHER pid=\([0-9]*\).*/\1/p' "$OUTD/preflight.txt" 2> /dev/null | head -1)
echo "qvm-start-daemon watcher: now pid $(watcher_pid) (preflight: ${w0:-not recorded}) $([ -n "$w0" ] && [ "$(watcher_pid)" = "$w0" ] && echo unchanged)"
x_session
echo "screen saver: $(xdbus xfce4-screensaver-command --query 2>&1 | tr '\n' ' ')"
echo "perf2bm processes left: $(pgrep -af perf2bm | grep -c -v -e "restore.sh" -e pgrep)"
echo "perf2bm LVs: $(lvs --noheadings -o lv_name 2> /dev/null | grep -c perf2bm)"
echo "clipboard files: $(stat -c '%n:%s:%y' /run/qubes/qubes-clipboard.bin* 2> /dev/null | tr '\n' ' ')"
echo "/run/qubes owner and mode: $(stat -c '%a %U:%G' /run/qubes) (tmpfiles.d sets 2770 root:qubes)"
echo "kit directory left for 'cleanup': $D0 ($(du -sh "$D0" 2> /dev/null | cut -f1))"
