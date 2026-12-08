#!/bin/bash
# Runs as root inside the throwaway HVM qube pb-platform-2, detached from
# qrexec.  This qube is the blkback backend of a tmpfs-backed loop device that
# dom0 attaches (xl block-attach) to this qube's own stubdomain, i.e. a normal
# cross-domain blkfront/blkback pair confined to one throwaway qube.  Only the
# patched xen-blkback is exercised here; the stock behaviour was measured in
# dom0 and in pb-platform-1.  Results go to /dev/kmsg (qube console log).
k() { echo "PBJOB: $*" > /dev/kmsg; }
cd /root/pb || exit 1
exec > /root/pb/job.out 2>&1
irqsum() { awk -v k="$1" '$1==k":"{s=0;for(i=2;i<=NF;i++) if($i~/^[0-9]+$/) s+=$i; print s}' /proc/interrupts; }
tmrsum() { awk '/xen-percpu/ && /virq/ && /timer[0-9]/ {for(i=2;i<=NF;i++) if($i~/^[0-9]+$/) s+=$i} END{print s+0}' /proc/interrupts; }
rings() { ps -eo pid,comm | awk '$2 ~ /^[0-9]+\.xvdi-[0-9]+$/ {printf "%s=%s ", $2, $1}'; }
measure() {  # label seconds step
    local c0 t0 c1 t1 out
    c0=$(irqsum CAL); t0=$(tmrsum)
    out=$(python3 /root/pb/thr-series.py '^[0-9]+\.xvdi-[0-9]+$' "$2" "$3" |
          awk '/^t=/{printf "%s ", $0} /^# (per-thread|total)/{printf "%s ", $0}')
    c1=$(irqsum CAL); t1=$(tmrsum)
    k "$1: $out| whole qube: CAL/s=$(( (c1 - c0) / $2 )) timer-irq/s=$(( (t1 - t0) / $2 ))"
}
waitrings() {
    for _ in $(seq 1 600); do [ -n "$(rings)" ] && return 0; sleep 2; done
    k "no ring threads after 20 min"; return 1
}
waitnorings() {
    for _ in $(seq 1 900); do [ -z "$(rings)" ] && return 0; sleep 2; done
    k "ring threads still present after 30 min"; return 1
}

k "start $(uname -r)"
measure Q0-no-vbd-baseline 30 10
modprobe -r xen_blkback || k "rmmod stock failed"
insmod /root/pb/xen-blkback-patched.ko || { k "insmod FAILED"; exit 1; }
k "patched module loaded srcversion=$(cat /sys/module/xen_blkback/srcversion) taint=$(cat /proc/sys/kernel/tainted)"
truncate -s 32M /tmp/pbdisk.img
LOOP=$(losetup -f --show /tmp/pbdisk.img)
k "loop ready $LOOP (attach it now)"
waitrings || exit 1
k "patched rings: $(rings)"
measure P1-after-connect 120 10
measure P2-idle 60 10

t0=$(cut -d' ' -f1 /proc/uptime)
truncate -s 48M /tmp/pbdisk.img
losetup -c "$LOOP"
k "P3-resize: losetup -c at uptime $t0 while the ring sleeps"
sleep 10

( sleep 6; sync; echo 2 > /proc/sys/vm/drop_caches; sleep 6; echo 2 > /proc/sys/vm/drop_caches ) &
measure P4-reclaim-kicks 20 2
wait

echo freezer > /sys/power/pm_test
f0=$(date +%s.%N); echo freeze > /sys/power/state; rc=$?; f1=$(date +%s.%N)
echo none > /sys/power/pm_test
k "P5-freezer: pm_test=freezer rc=$rc elapsed=$(awk -v a="$f0" -v b="$f1" 'BEGIN{printf "%.1f", b-a}')s"
measure P6-after-thaw 30 10

k "ready for detach"
waitnorings || exit 1
sleep 5
rmmod xen_blkback && k "P7: patched module unloaded cleanly" || k "P7: rmmod patched FAILED"
modprobe xen_blkback && k "P7: stock module restored"
losetup -d "$LOOP"; rm -f /tmp/pbdisk.img
k "done"
