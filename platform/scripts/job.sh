#!/bin/bash
# Runs as root inside the throwaway qube pb-platform-1, detached from qrexec.
# The qube is both blkback backend and blkfront frontend of a tmpfs-backed
# loop device (self-attach).  Results are written to /dev/kmsg so that they
# appear in the qube's console log, which dom0 can read even if qrexec stalls.
# A/B in one boot: stock xen-blkback first, then the backend driver is
# unbound (allow_rebind keeps the frontend connected), the module replaced by
# the patched build and re-bound.
k() { echo "PBJOB: $*" > /dev/kmsg; }
cd /root/pb || exit 1
exec > /root/pb/job.out 2>&1
irqsum() { awk -v k="$1" '$1==k":"{s=0;for(i=2;i<=NF;i++) if($i~/^[0-9]+$/) s+=$i; print s}' /proc/interrupts; }
tmrsum() { awk '/xen-percpu.*-virq timer/{for(i=2;i<=NF;i++) if($i~/^[0-9]+$/) s+=$i} END{print s+0}' /proc/interrupts; }
rings() { ps -eo pid,comm | awk '$2 ~ /^[0-9]+\.xvdi-[0-9]+$/ {printf "%s=%s ", $2, $1}'; }
measure() {  # label seconds step
    local c0 t0 c1 t1 out
    c0=$(irqsum CAL); t0=$(tmrsum)
    out=$(python3 /root/pb/thr-series.py '^[0-9]+\.xvdi-[0-9]+$' "$2" "$3" |
          awk '/^t=/{printf "%s ", $0} /^# (per-thread|total)/{printf "%s ", $0}')
    c1=$(irqsum CAL); t1=$(tmrsum)
    k "$1: $out| whole qube: CAL/s=$(( (c1 - c0) / $2 )) timer-irq/s=$(( (t1 - t0) / $2 ))"
}
readtest() {  # label
    if timeout -s KILL 90 dd if=/dev/xvdi of=/dev/null bs=4k count=1 iflag=direct status=none; then
        k "$1: 4k O_DIRECT read OK"
    else
        k "$1: 4k O_DIRECT read FAILED rc=$?"; echo w > /proc/sysrq-trigger
    fi
}
waitrings() {
    for _ in $(seq 1 600); do
        [ -n "$(rings)" ] && return 0
        sleep 2
    done
    k "no ring threads after 20 min"; return 1
}

k "start $(uname -r) srcversion=$(cat /sys/module/xen_blkback/srcversion)"
truncate -s 32M /tmp/pbdisk.img
LOOP=$(losetup -f --show /tmp/pbdisk.img)
k "loop ready $LOOP (attach it now)"
waitrings || exit 1
k "stock rings: $(rings)"
sleep 20
readtest A-stock
sleep 10
measure A-stock-idle 60 10

BE=$(ls /sys/bus/xen-backend/drivers/vbd/ | grep '^vbd-' | head -1)
k "unbinding $BE"
echo "$BE" > /sys/bus/xen-backend/drivers/vbd/unbind
sleep 5
rmmod xen_blkback && k "stock module removed" || k "rmmod stock FAILED"
insmod /root/pb/xen-blkback-patched.ko && k "patched module loaded srcversion=$(cat /sys/module/xen_blkback/srcversion) taint=$(cat /proc/sys/kernel/tainted)" || { k "insmod FAILED"; exit 1; }
waitrings || exit 1
k "patched rings: $(rings)"
sleep 20
readtest B-patched
sleep 10
measure B-patched-idle 60 10

dd if=/dev/urandom of=/tmp/pat.bin bs=1M count=8 status=none
if timeout -s KILL 300 dd if=/tmp/pat.bin of=/dev/xvdi bs=1M oflag=direct status=none &&
   timeout -s KILL 300 dd if=/dev/xvdi of=/tmp/back.bin bs=1M count=8 iflag=direct status=none &&
   cmp -s /tmp/pat.bin /tmp/back.bin; then
    k "C-patched-io: 8 MiB O_DIRECT write+read back DATA_OK sha256=$(sha256sum < /tmp/pat.bin | cut -c1-16)"
else
    k "C-patched-io: FAILED"
fi
for i in $(seq 0 255); do
    timeout -s KILL 60 dd if=/dev/urandom of=/dev/xvdi bs=4k count=1 seek=$((i * 7)) oflag=direct status=none
done
rm -f /tmp/pat.bin /tmp/back.bin
k "C-patched-io: 256 x 4k writes done, now idle"
measure D-patched-after-io 100 10

t0=$(cut -d' ' -f1 /proc/uptime)
truncate -s 48M /tmp/pbdisk.img
losetup -c "$LOOP"
k "E-resize: losetup -c at uptime $t0 (ring idle)"
sleep 5
k "E-resize: frontend xvdi size now $(cat /sys/block/xvdi/size) sectors (expect 98304)"

( sleep 6; sync; echo 2 > /proc/sys/vm/drop_caches; sleep 6; echo 2 > /proc/sys/vm/drop_caches ) &
measure F-reclaim-kicks 20 2
wait

echo freezer > /sys/power/pm_test
f0=$(date +%s.%N); echo freeze > /sys/power/state; rc=$?; f1=$(date +%s.%N)
echo none > /sys/power/pm_test
k "G-freezer: pm_test=freezer rc=$rc elapsed=$(awk -v a="$f0" -v b="$f1" 'BEGIN{printf "%.1f", b-a}')s"
readtest G-after-thaw

BE=$(ls /sys/bus/xen-backend/drivers/vbd/ | grep '^vbd-' | head -1)
echo "$BE" > /sys/bus/xen-backend/drivers/vbd/unbind
sleep 5
rmmod xen_blkback && k "H: patched module unloaded cleanly" || k "H: rmmod patched FAILED"
modprobe xen_blkback && k "H: stock module restored srcversion=$(cat /sys/module/xen_blkback/srcversion)"
waitrings && k "H: stock rings back: $(rings)"
k "done"
