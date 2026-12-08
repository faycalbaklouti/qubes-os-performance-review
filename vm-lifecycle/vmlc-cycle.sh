#!/bin/bash
# usage: vmlc-cycle.sh VM N  -> start, WaitForSession timing, in-qube read-only data, shutdown
set -u
VM=$1 N=$2 D=/tmp/vmlc
xl list > $D/xl-before-$N.txt
QPING=1 /tmp/vmlc/run.sh start "$VM" "start$N"
if ! grep -q "rc=0" $D/start$N.summary; then
  echo "start failed, aborting cycle"; qvm-kill "$VM"; exit 1
fi
T0=$EPOCHREALTIME
timeout 200 qvm-run --no-autostart --service --no-gui "$VM" qubes.WaitForSession < /dev/null > /dev/null 2>&1
T1=$EPOCHREALTIME
echo "waitforsession_after_start=$(python3 -c "print(round($T1-$T0,3))")" >> $D/start$N.summary
T0=$EPOCHREALTIME
timeout 100 qvm-run --no-autostart -p --no-gui "$VM" true
T1=$EPOCHREALTIME
echo "vmshell_true_warm=$(python3 -c "print(round($T1-$T0,3))")" >> $D/start$N.summary
timeout 200 qvm-run --no-autostart -p --no-gui -u root "$VM" 'echo "== analyze"; systemd-analyze; echo "== chain"; systemd-analyze critical-chain --no-pager; echo "== chain qrexec"; systemd-analyze critical-chain --no-pager qubes-qrexec-agent.service; echo "== chain gui"; systemd-analyze critical-chain --no-pager qubes-gui-agent.service; echo "== blame"; systemd-analyze blame --no-pager | head -45; echo "== user blame"; runuser -u user -- env XDG_RUNTIME_DIR=/run/user/1000 systemd-analyze --user blame --no-pager 2>&1 | head -25; echo "== user chain"; runuser -u user -- env XDG_RUNTIME_DIR=/run/user/1000 systemd-analyze --user critical-chain --no-pager 2>&1 | head -30; echo "== reload"; journalctl -b -o short-monotonic --no-pager | grep -E "Reload|Reloading"; echo "== journal key"; journalctl -b -o short-unix --no-pager | grep -E "Started (qubes|systemd-user|user@|session)|Finished (qubes|systemd-user)|Reached target (multi-user|graphical|basic|sysinit|network)|Startup finished|qrexec-agent|qubes-gui|Starting qubes|unbound-anchor|raid-check" | head -80; echo "== dmesg tsc"; dmesg | grep -E "pagetable_dying|Fast TSC|Detected .* MHz"; echo "== uptime"; cat /proc/uptime' > $D/inqube$N.txt 2>&1
sleep 2
QPING=1 /tmp/vmlc/run.sh shutdown "$VM" "shut$N"
