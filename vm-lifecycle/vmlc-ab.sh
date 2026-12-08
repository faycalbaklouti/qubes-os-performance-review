#!/bin/bash
# usage: vmlc-ab.sh VM TAG  -> boot, collect guest-side boot timeline (read-only), shut down
set -u
VM=$1 TAG=$2 D=/tmp/vmlc/ab
mkdir -p $D
T0=$EPOCHREALTIME
timeout 300 qvm-start "$VM"; RC=$?
T1=$EPOCHREALTIME
echo "tag=$TAG start_rc=$RC qvm_start_s=$(python3 -c "print(round($T1-$T0,3))")" > $D/$TAG.txt
if [ $RC -ne 0 ]; then qvm-kill "$VM"; exit 1; fi
timeout 200 qvm-run --no-autostart -p --no-gui -u root "$VM" '
systemd-analyze | head -1
journalctl -b -o short-monotonic --no-pager | grep -E "Starting qubes-mount-dirs|Finished qubes-mount-dirs|Reload requested|Reloading finished|Reached target (local-fs|sysinit|basic|network|multi-user).target|Started qubes-qrexec-agent|Started qubes-gui-agent|Startup finished|Mounting home.mount|Started dbus-broker.service|Starting dbus-broker.service"
dmesg | grep -E "Fast TSC|pagetable_dying"
' >> $D/$TAG.txt 2>&1
timeout 200 qvm-shutdown --wait "$VM" || qvm-kill "$VM"
cat $D/$TAG.txt
