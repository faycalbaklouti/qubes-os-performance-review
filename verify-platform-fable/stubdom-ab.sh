#!/bin/bash
# dom0: CPU time of an idle HVM qube's stubdomain with the emulated VGA + qubes-gui display
# (default) versus video-model=none (QEMU runs with -display none: no display refresh timer).
# One throwaway HVM qube, no viewer attached to the stubdomain in either run.
set -u
VM=pb-verify-pf3
log() { echo; echo "### $(date -u +%FT%TZ) $*"; }
cleanup() { qvm-kill "$VM" 2>/dev/null; sleep 3; qvm-remove -f "$VM"; echo "remaining: $(qvm-ls --raw-data --fields NAME | grep -c pb-verify-pf)"; }
trap cleanup EXIT
qvm-create --class AppVM --label red --template fedora-44-xfce "$VM" || exit 1
qvm-prefs "$VM" virt_mode hvm; qvm-prefs "$VM" memory 400; qvm-prefs "$VM" maxmem 1500; qvm-prefs "$VM" netvm ''
for mode in vga none; do
    [ $mode = none ] && qvm-features "$VM" video-model none
    log "[$mode] start"
    timeout 600 qvm-start "$VM" || { echo "[$mode] START FAILED"; continue; }
    DM=$(xl domid "$VM-dm"); DU=$(xl domid "$VM")
    uuid=$(xenstore-read /local/domain/$DM/vm)
    echo "[$mode] stubdom domid $DM; display args: $(xenstore-ls $uuid/image/dm-argv | grep -A1 -e '"-display"' -e VGA | awk -F'"' '{printf "%s ", $2}')"
    echo "[$mode] qubes-guid attached to the stubdomain: $(pgrep -af qubes-guid | grep -c -- "-d $DM ")"
    sleep 150
    python3 - "$DM" "$DU" "$mode" <<'EOF'
import sys, time
import xen.lowlevel.xc as x
xc = x.xc(); dm, du, mode = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
def t(d): return [i for i in xc.domain_getinfo(d, 1) if i["domid"] == d][0]["cpu_time"]
for n in range(3):
    a = (t(dm), t(du)); time.sleep(30); b = (t(dm), t(du))
    print("[%s] 30 s window %d: stubdomain %.1f ms CPU (%.2f ms/s); qube itself %.1f ms CPU" % (mode, n + 1, (b[0]-a[0])/1e6, (b[0]-a[0])/30e6, (b[1]-a[1])/1e6))
EOF
    qvm-run -p --no-gui "$VM" 'uptime; ls /sys/class/drm 2>/dev/null | tr "\n" " "; cat /sys/class/graphics/fb0/name 2>/dev/null' 2>&1 | head -3
    qvm-shutdown --wait --timeout 120 "$VM" || qvm-kill "$VM"
    sleep 5
done
log done
