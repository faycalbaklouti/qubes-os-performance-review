#!/bin/bash
# dom0 orchestrator: xen-blkback idle-wakeup A/B test using ONLY the throwaway
# qubes pb-platform-1 (block backend, driver domain) and pb-platform-2
# (frontend).  Touches no other qube; dom0 blkback is untouched.  Not run:
# the lab allowed only one throwaway qube at a time.
# usage: orchestrate.sh  (run from /tmp/pb-platform in dom0)
set -u
BE=pb-platform-1; FE=pb-platform-2   # two throwaway qubes: backend and frontend
D=/tmp/pb-platform
Q() { local vm=$1; shift; timeout 2400 qrexec-client -w 900 -d "$vm" "root:bash -s" "$@"; }
log() { echo; echo "### $(date -u +%FT%TZ) $*"; }
dev=""
attach() { qvm-block attach "$FE" "$BE:$dev" && sleep 30 && log "attached $BE:$dev -> $FE"; }
detach() { qvm-block detach "$FE" "$BE:$dev"; sleep 10; log "detached"; }

log "copy helpers + modules to $BE"
tar cz -C "$D" thr-series.py be-measure.sh xen-blkback-orig.ko xen-blkback-patched.ko |
    qrexec-client -w 900 -d "$BE" "root:mkdir -p /root/pb && tar xz -C /root/pb && sha256sum /root/pb/*.ko"

log "backend setup (stock xen-blkback from the qube's modules.img)"
Q "$BE" <<'EOF'
set -e
truncate -s 32M /tmp/pbdisk.img   # tmpfs: no writes to the lab disk image
losetup -f --show /tmp/pbdisk.img
df -h /tmp | tail -1
lsmod | grep xen_blkback
modinfo -F signer xen-blkback || true
EOF
sleep 10
qvm-block list "$BE"
dev=$(qvm-block list "$BE" | awk -v b="$BE" '$1 ~ "^"b":loop" {split($1,a,":"); print a[2]; exit}')
[ -n "$dev" ] || { echo "no loop device exported"; exit 1; }

log "A: stock module, idle ring, 60 s"
attach
Q "$BE" <<'EOF'
bash /root/pb/be-measure.sh 60 A-stock-idle
EOF
detach

log "swap to patched module"
Q "$BE" <<'EOF'
set -e
rmmod xen_blkback
insmod /root/pb/xen-blkback-patched.ko
lsmod | grep xen_blkback
dmesg | tail -3
EOF

log "B: patched module, idle ring, 60 s"
attach
Q "$BE" <<'EOF'
bash /root/pb/be-measure.sh 60 B-patched-idle
EOF

log "C: frontend I/O with data verification (patched backend)"
Q "$FE" <<'EOF'
set -e
lsblk /dev/xvdi
cat /sys/block/xvdi/size
cat /sys/block/xvdi/mq/*/nr_tags 2>/dev/null | head -2
dd if=/dev/urandom of=/tmp/pat.bin bs=1M count=8 status=none
t0=$(date +%s.%N)
dd if=/tmp/pat.bin of=/dev/xvdi bs=1M oflag=direct status=none
dd if=/dev/xvdi of=/tmp/back.bin bs=1M count=8 iflag=direct status=none
t1=$(date +%s.%N)
sha256sum /tmp/pat.bin /tmp/back.bin
cmp /tmp/pat.bin /tmp/back.bin && echo DATA_OK
echo "rw 2x8MiB O_DIRECT took $(awk -v a=$t0 -v b=$t1 "BEGIN{printf \"%.2f\", b-a}") s"
# 4k random-ish small writes to create many persistent grants
for i in $(seq 0 255); do dd if=/dev/urandom of=/dev/xvdi bs=4k count=1 seek=$((i*7)) oflag=direct status=none; done   # 7 MiB span < 32 MiB
echo SMALLIO_DONE $(date -u +%T)
rm -f /tmp/pat.bin /tmp/back.bin
EOF

log "D: patched, after I/O: watch the persistent-grant purge wake (~60 s), 120 s"
Q "$BE" <<'EOF'
bash /root/pb/be-measure.sh 120 D-patched-after-io
EOF

log "E: online resize while the ring sleeps (patched)"
Q "$BE" <<'EOF'
LOOP=$(losetup -j /tmp/pbdisk.img | cut -d: -f1)
t0=$(cut -d' ' -f1 /proc/uptime)
truncate -s 48M /tmp/pbdisk.img
losetup -c "$LOOP"
t1=$(cut -d' ' -f1 /proc/uptime)
sleep 3
echo "losetup -c at uptime $t0..$t1"
dmesg | grep "VBD Resize" | tail -2
EOF
Q "$FE" <<'EOF'
echo "frontend xvdi size now: $(cat /sys/block/xvdi/size) sectors (expect 98304)"
dmesg | grep -i -E "xvdi|capacity" | tail -2
EOF

log "F: memory-pressure kick (drop_caches runs the xenbus backend shrinker)"
Q "$BE" <<'EOF'
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' 20 1 > /root/pb/F.txt &
sleep 6; sync; echo 2 > /proc/sys/vm/drop_caches; echo "drop_caches #1 at ~6s"
sleep 6; echo 2 > /proc/sys/vm/drop_caches; echo "drop_caches #2 at ~12s"
wait; cat /root/pb/F.txt
EOF

log "G: freezer test (pm_test=freezer) with the patched module"
Q "$BE" <<'EOF'
cat /sys/power/state; cat /sys/power/pm_test
echo freezer > /sys/power/pm_test
t0=$(date +%s.%N); echo freeze > /sys/power/state; rc=$?; t1=$(date +%s.%N)
echo none > /sys/power/pm_test
echo "freeze rc=$rc elapsed=$(awk -v a=$t0 -v b=$t1 "BEGIN{printf \"%.2f\", b-a}")s"
dmesg | grep -i -E "Freezing|refusing|PM: suspend|suspend debug" | tail -8
EOF

log "H: teardown, unload patched module, restore stock"
detach
Q "$BE" <<'EOF'
rmmod xen_blkback && echo RMMOD_OK
modprobe xen_blkback && lsmod | grep xen_blkback
losetup -d $(losetup -j /tmp/pbdisk.img | cut -d: -f1)
rm -f /tmp/pbdisk.img
dmesg | grep -i -E "blkback|BUG|WARN|Oops" | tail -10
EOF
log done
