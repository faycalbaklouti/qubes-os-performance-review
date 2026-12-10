#!/bin/bash
# usage: preflight.sh QUBE TEMPLATE      (read-only: changes nothing in dom0)
# Versions, the installed qubes-guid against the kit's copy of the shipped binary, tools, tracefs/uprobes,
# SELinux, mount options, the desktop session and its qvm-start-daemon watcher, the screen saver, qubes.
set -uo pipefail
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
QUBE=$1
TEMPLATE=$2
exec > >(tee "$OUTD/preflight.txt") 2>&1
echo "HOST $(hostname) date=$(date -u +%FT%TZ) uptime=$(uptime | sed 's/^ *//')"
echo "RELEASE $(cat /etc/qubes-release 2> /dev/null || echo unknown)"
for p in qubes-release qubes-gui-daemon qubes-gui-dom0 qubes-gui-daemon-selinux qubes-core-dom0 qubes-core-admin-client \
    qubes-libvchan-xen xen-libs xen-hypervisor kernel python3-xlib xdotool util-linux xorg-x11-server-Xorg xfwm4 \
    xfce4-screensaver strace perf; do
    { rpm -q "$p" 2>&1 || true; } | sed 's/^/PKG /'
done
echo "KERNEL running=$(uname -r) $(grep -h -E '^CONFIG_(UPROBES|UPROBE_EVENTS)=' "/boot/config-$(uname -r)" 2> /dev/null | tr '\n' ' ')"
xl info | grep -E '^(xen_version|xen_extra|nr_cpus|total_memory|free_memory|xen_commandline)' | sed 's/^/XEN /'
echo "GUID /usr/bin/qubes-guid $(stat -c '%A %U:%G %s' /usr/bin/qubes-guid) sha256=$(sha256sum < /usr/bin/qubes-guid | cut -c1-64)"
if [ -s "$D0/bins/SHA256SUMS" ]; then
    want=$(awk '$2 == "qubes-guid.distro" {print $1}' "$D0/bins/SHA256SUMS")
    if [ "$(sha256sum < /usr/bin/qubes-guid | cut -c1-64)" = "$want" ]; then
        echo "GUID MATCH: dom0 runs the shipped binary the kit was built against ($(sed -n 's/^VERSION_RELEASE=//p' "$D0/bins/BUILD-INFO.txt"))"
    else
        echo "GUID MISMATCH: /usr/bin/qubes-guid is not the kit's qubes-guid.distro ($want): rebuild the kit for $(rpm -q qubes-gui-daemon)"
    fi
fi
echo "GUID rpm -V qubes-gui-daemon: $(rpm -V qubes-gui-daemon 2>&1 | tr '\n' ';')(rc=${PIPESTATUS[0]})"
for lib in /usr/lib64/libvchan-xen.so* /usr/lib64/libxenvchan.so*; do
    [ -f "$lib" ] && [ ! -L "$lib" ] && echo "LIB $lib sha256=$(sha256sum < "$lib" | cut -c1-64) owner=$(rpm -qf "$lib")"
done
for t in python3 runuser unshare nsenter setsid flock findmnt mountpoint xdotool strace perf; do
    echo "TOOL $t=$(command -v "$t" || echo missing)"
done
x_session
echo "TOOL python3-xlib=$(xrun python3 -c 'import Xlib' 2> /dev/null && echo present || echo missing)"
T=/sys/kernel/tracing
[ -d "$T/events" ] || T=/sys/kernel/debug/tracing
echo "TRACE tracefs=$(findmnt -n -o TARGET -t tracefs | tr '\n' ' ') uprobe_events=$([ -w "$T/uprobe_events" ] && echo writable || echo missing) instances=$([ -d "$T/instances" ] && echo yes || echo no) existing_uprobes=$(grep -c . "$T/uprobe_events" 2> /dev/null || true) perf2bm_uprobes=$(grep -c perf2bmguid "$T/uprobe_events" 2> /dev/null || true)"
echo "SELINUX $(getenforce 2> /dev/null || echo 'getenforce missing') label=$(stat -c %C /usr/bin/qubes-guid 2> /dev/null || true)"
for m in /tmp /run /run/qubes; do echo "MOUNT $m $(findmnt -n -o FSTYPE,OPTIONS --target "$m")"; done
echo "RUNQUBES $(stat -c '%a %U:%G' /run/qubes) (tmpfiles.d sets 2770 root:qubes)"
echo "MOUNT $BINDIR $(mountpoint -q "$BINDIR" && findmnt -n -o FSTYPE,OPTIONS "$BINDIR" || echo 'not mounted (install-bins.sh mounts it)')"
echo "GROUP $XUSER in qubes: $(id -nG "$XUSER" | tr ' ' '\n' | grep -qx qubes && echo yes || echo NO)"
WPID=$(watcher_pid)
echo "SESSION display=$XDISPLAY xauthority=$XAUTH env_from_pid=$XENVPID"
if [ -n "$WPID" ]; then
    echo "WATCHER pid=$WPID started=$(ps -o lstart= -p "$WPID") cgroup=$(awk -F: '$1 == "0" {print $3}' "/proc/$WPID/cgroup") argv=$(tr '\0' ' ' < "/proc/$WPID/cmdline")"
    echo "WATCHER env names: $(tr '\0' '\n' < "/proc/$WPID/environ" | cut -d= -f1 | sort | tr '\n' ' ')"
else
    echo "WATCHER NOT RUNNING: qvm-start-daemon --watch is missing; the kit copies its environment and cgroup"
fi
grep -v -E '^\s*(#|$)' /etc/qubes/guid.conf 2> /dev/null | sed 's/^/GUIDCONF /'
grep -h -E '^qubes\.ClipboardPaste' /etc/qubes/policy.d/*.policy 2> /dev/null | sed 's/^/POLICY /'
stat -c 'CLIPBOARD %n %s bytes %U:%G mode %a modified %y' /run/qubes/qubes-clipboard.bin* 2> /dev/null || echo "CLIPBOARD no files"
pgrep -a -u "$XUSER" -f 'xfce4-screensaver|xscreensaver|light-locker|xss-lock|xfce4-power-manager' | sed 's/^/SCREENSAVER process /' || echo "SCREENSAVER process none"
echo "SCREENSAVER query: $(xdbus xfce4-screensaver-command --query 2>&1 | tr '\n' ' ')"
echo "QVM-LS"; qvm-ls 2>&1 | grep -v '^please wait' | sed 's/^/  /'
echo "RUNNING $(qvm-ls --running --raw-list 2> /dev/null | tr '\n' ' ')"
for p in $(pgrep -x qubes-guid || true); do
    echo "GUIDPROC pid=$p arm=$(arm_of_pid "$p") argv=$(tr '\0' ' ' < "/proc/$p/cmdline")"
done
echo "EVTCHN qubes-guid IRQs now: $(irqs_named evtchn:qubes-guid | tr '\n' ' ')"
if qvm-check -q "$TEMPLATE" 2> /dev/null; then
    echo "TEMPLATE $TEMPLATE $(for p in virt_mode kernel memory maxmem vcpus; do printf '%s=%s ' "$p" "$(qvm-prefs "$TEMPLATE" "$p")"; done)"
else
    echo "TEMPLATE $TEMPLATE MISSING"
fi
if qvm-check -q "$QUBE" 2> /dev/null; then
    echo "QUBE $QUBE exists throwaway=$(is_throwaway "$QUBE" && echo yes || echo NO-will-refuse) gui_feature_off=$(gui_feature_off "$QUBE" && echo yes || echo no)"
else
    echo "QUBE $QUBE does not exist yet (create makes it)"
fi
echo "LOAD $(cat /proc/loadavg) $(free -m | awk '/^Mem:/ {print "mem_avail_mb=" $7}')"
