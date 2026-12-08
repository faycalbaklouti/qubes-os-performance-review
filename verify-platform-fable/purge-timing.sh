#!/bin/bash
# dom0: precise persistent-grant purge timing, stock vs patched xen-blkback, in the
# throwaway pair pb-verify-pf1 (backend) / pb-verify-pf2 (frontend).  Read-only I/O
# with O_DIRECT (no udev re-probe afterwards), so "last use" is well defined.
set -u
BE=pb-verify-pf1; FE=pb-verify-pf2; D=/tmp/pb-verify-pf
Q() { local vm=$1; shift; timeout 900 qrexec-client -w 600 -d "$vm" "root:bash -s" "$@"; }
log() { echo; echo "### $(date -u +%FT%TZ) $*"; }
cleanup() { log "cleanup"; qvm-kill "$FE" 2>/dev/null; qvm-kill "$BE" 2>/dev/null; sleep 5; qvm-remove -f "$FE" "$BE"; echo "remaining pb-verify-pf qubes: $(qvm-ls --raw-data --fields NAME | grep -c pb-verify-pf)"; }
trap cleanup EXIT
log "create throwaway qubes"
for vm in $BE $FE; do
    qvm-create --class AppVM --label red --template fedora-44-xfce "$vm" || exit 1
    qvm-prefs "$vm" memory 400; qvm-prefs "$vm" maxmem 1500; qvm-prefs "$vm" netvm ''
done
qvm-start "$BE" || exit 1; qvm-start "$FE" || exit 1
tar cz -C "$D" thr-series.py tr.sh xen-blkback-patched.ko |
    timeout 600 qrexec-client -w 600 -d "$BE" "root:mkdir -p /root/pb && tar xz -C /root/pb && sha256sum /root/pb/*.ko"
for mod in stock patched; do
log "[$mod] load module, create loop device"
Q "$BE" <<EOF
for i in 1 2 3 4 5; do rmmod xen_blkback 2>/dev/null; grep -q xen_blkback /proc/modules || break; sleep 2; done
if [ $mod = stock ]; then modprobe xen_blkback; else insmod /root/pb/xen-blkback-patched.ko; fi
echo "module: taint=\$(cat /proc/sys/kernel/tainted) has_poll=\$(grep -c xen_vbd_size_poll /proc/kallsyms)"
truncate -s 64M /tmp/pbdisk2.img; losetup -f --show /tmp/pbdisk2.img
EOF
sleep 8
dev=$(qvm-block list "$BE" | awk -v b="$BE" '$1 ~ "^"b":loop" {split($1,a,":"); print a[2]; exit}')
[ -n "$dev" ] || { echo "no loop device"; exit 1; }
qvm-block attach "$FE" "$BE:$dev" || exit 1
log "[$mod] attached; wait 75 s so that grants from the initial probing are gone"
sleep 75
Q "$BE" <<'EOF'
. /root/pb/tr.sh; tr_start xen_blkbk_unmap_purged_grants xen_blkif_be_int xen_blkbk_unmap_prepare
echo 'comm ~ "*.xvdi-*"' > $T/events/sched/sched_wakeup/filter; echo 1 > $T/events/sched/sched_wakeup/enable
EOF
Q "$FE" <<'EOF'
for c in 0 1; do taskset -c $c dd if=/dev/xvdi of=/dev/null bs=1M count=8 skip=$((c*16)) iflag=direct status=none && echo "big read cpu$c ok"; done
sleep 5
for c in 0 1; do taskset -c $c dd if=/dev/xvdi of=/dev/null bs=4k count=1 skip=$((c*4096+7)) iflag=direct status=none && echo "single 4k read cpu$c ok (5 s later)"; done
EOF
Q "$BE" <<EOF
. /root/pb/tr.sh
python3 /root/pb/thr-series.py '^[0-9]+\\.xvd' 80 80 | tail -2
tr_stop; echo 0 > \$T/events/sched/sched_wakeup/enable; echo 0 > \$T/events/sched/sched_wakeup/filter
fe=\$(grep xen_blkif_be_int \$T/trace | head -1 | awk '{print \$4}' | tr -d :); le=\$(grep xen_blkif_be_int \$T/trace | tail -1 | awk '{print \$4}' | tr -d :)
echo "[$mod] request completions (xen_blkbk_unmap_prepare): \$(grep -c xen_blkbk_unmap_prepare \$T/trace); frontend event times (x count): \$(grep xen_blkif_be_int \$T/trace | awk '{t=\$4; sub(":","",t); printf "%.1f\\n", t}' | uniq -c | awk '{printf "%s(x%s) ", \$2, \$1}' | cut -c1-300)"
echo "[$mod] frontend events: \$(grep -c xen_blkif_be_int \$T/trace), first \$fe last \$le"
grep xen_blkbk_unmap_purged_grants \$T/trace | awk -v le=\$le -v m=$mod '{t=\$4; sub(":","",t); printf "[%s] purge work at %s = last event + %.3f s (%s)\n", m, t, t-le, \$1}'
echo "[$mod] ring thread wake-ups after the last frontend event: \$(grep sched_wakeup: \$T/trace | awk -v le=\$le '{t=\$4; sub(":","",t); if (t>le+0.5) n++} END {print n+0}')"
grep sched_wakeup: \$T/trace | awk -v le=\$le -v m=$mod '{t=\$4; sub(":","",t); if (t>le+0.5) {c=\$0; sub(/.*comm=/,"",c); sub(/ pid.*/,"",c); printf "%s@+%.3f ", c, t-le}}' | cut -c1-600; echo
tr_off
EOF
qvm-block detach "$FE" "$BE:$dev"; sleep 5
Q "$BE" <<'EOF'
losetup -d $(losetup -j /tmp/pbdisk2.img | cut -d: -f1); rm -f /tmp/pbdisk2.img
EOF
done
Q "$BE" <<'EOF'
for i in 1 2 3 4 5; do rmmod xen_blkback 2>/dev/null; grep -q xen_blkback /proc/modules || break; sleep 2; done
modprobe xen_blkback; echo "stock restored; problems in kernel log: $(dmesg | grep -c -i -E 'BUG|WARNING|Oops|call trace')"
EOF
log "purge-timing done"
