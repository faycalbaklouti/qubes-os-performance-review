#!/bin/bash
# Round-2 supplementary live test of xen-blkback v2 (run from dom0): the phases
# of orchestrate-v2.sh that were invalidated when its reconnect stress left a
# regular file /dev/xvdi in the frontend.  Throwaway qubes pb-platform-1
# (backend) and pb-platform-2 (frontend) only, removed at the end; test data in
# tmpfs; dom0's own blkback untouched.
set -u
BE=pb-platform-1; FE=pb-platform-2
D=/tmp/pb-platform-v2
Q() { local vm=$1; shift; timeout 1500 qrexec-client -w 600 -d "$vm" "root:bash -s" "$@"; }
log() { echo; echo "### $(date -u +%FT%TZ) $*"; }
dev=""
cleanup() {
    log "cleanup: removing $BE $FE"
    qvm-block detach "$FE" "$BE:$dev" 2>/dev/null
    qvm-kill "$FE" 2>/dev/null; qvm-kill "$BE" 2>/dev/null
    sleep 5
    qvm-remove -f "$FE" "$BE"
    echo "remaining pb-platform qubes: $(qvm-ls --raw-data --fields NAME | grep -c pb-platform)"
    log "cleanup done"
}
trap cleanup EXIT
attach() {
    local t0=$(date +%s.%N)
    qvm-block attach "$FE" "$BE:$dev" || { log "ATTACH FAILED"; return 1; }
    Q "$FE" <<'EOF'
for i in $(seq 1 60); do [ -b /dev/xvdi ] && break; sleep 1; done
[ -b /dev/xvdi ] && echo "xvdi present, $(cat /sys/block/xvdi/size) sectors, queues=$(ls /sys/block/xvdi/mq | wc -l)" || echo "XVDI MISSING"
EOF
    log "attached $BE:$dev -> $FE in $(awk -v a=$t0 -v b=$(date +%s.%N) 'BEGIN{printf "%.1f", b-a}') s"
}
detach() {
    local t0=$(date +%s.%N)
    qvm-block detach "$FE" "$BE:$dev"; local rc=$?
    log "detach rc=$rc in $(awk -v a=$t0 -v b=$(date +%s.%N) 'BEGIN{printf "%.1f", b-a}') s"
    sleep 5
}
small_io() {   # one verified burst on each queue; refuses to run without a block device
    Q "$FE" <<'EOF'
[ -b /dev/xvdi ] || { echo "SMALLIO skipped: /dev/xvdi is not a block device"; exit 0; }
for c in 0 1; do
  dd if=/dev/urandom of=/tmp/s$c.bin bs=1M count=4 status=none
  taskset -c $c dd if=/tmp/s$c.bin of=/dev/xvdi bs=1M seek=$((c*8)) oflag=direct status=none
  taskset -c $c dd if=/dev/xvdi bs=1M skip=$((c*8)) count=4 iflag=direct status=none | cmp - /tmp/s$c.bin && echo "SMALLIO cpu$c DATA_OK" || echo "SMALLIO cpu$c DATA_MISMATCH"
  rm -f /tmp/s$c.bin
done
EOF
}
freezer() {  # $1 label
    Q "$BE" <<EOF
echo freezer > /sys/power/pm_test
t0=\$(date +%s.%N); echo freeze > /sys/power/state; rc=\$?; t1=\$(date +%s.%N)
echo none > /sys/power/pm_test
echo "FREEZER $1: rc=\$rc elapsed=\$(awk -v a=\$t0 -v b=\$t1 'BEGIN{printf "%.2f", b-a}')s"
dmesg | grep -i -E "Freezing|refusing|suspend debug" | tail -4
EOF
}

log "create throwaway qubes"
for vm in $BE $FE; do
    qvm-create --class AppVM --label red --template fedora-44-xfce "$vm" || exit 1
    qvm-prefs "$vm" memory 400; qvm-prefs "$vm" maxmem 1500; qvm-prefs "$vm" netvm ''
    qvm-prefs "$vm" qrexec_timeout 900
done
qvm-start "$BE" || exit 1
qvm-start "$FE" || exit 1
log "qubes started"; xl list | grep pb-platform

log "copy helpers + v2 module to $BE, load v2, create the loop device"
tar cz -C "$D" thr-series.py be-measure.sh tr.sh xen-blkback-v2.ko |
    timeout 600 qrexec-client -w 600 -d "$BE" "root:mkdir -p /root/pb && tar xz -C /root/pb && sha256sum /root/pb/*.ko"
Q "$BE" <<'EOF'
for i in 1 2 3 4 5; do rmmod xen_blkback 2>/dev/null; grep -q xen_blkback /proc/modules || break; sleep 2; done
insmod /root/pb/xen-blkback-v2.ko && echo "INSMOD_V2_OK taint=$(cat /proc/sys/kernel/tainted) has_kick_all=$(grep -c xen_blkif_kick_all /proc/kallsyms)"
truncate -s 64M /tmp/pbdisk.img; losetup -f --show /tmp/pbdisk.img
EOF
sleep 8
dev=$(qvm-block list "$BE" | awk -v b="$BE" '$1 ~ "^"b":loop" {split($1,a,":"); print a[2]; exit}')
[ -n "$dev" ] || { echo "no loop device exported"; exit 1; }

log "S2: frontend connects only after the backing device was resized (rings are published while the size poll kicks), 5 cycles"
for i in 1 2 3 4 5; do
    Q "$FE" <<'EOF'
echo 0 > /sys/bus/xen/drivers_autoprobe && echo -n "autoprobe off; "
EOF
    qvm-block attach "$FE" "$BE:$dev" || { log "ATTACH FAILED"; break; }
    sleep 3
    Q "$BE" <<EOF
LOOP=\$(losetup -j /tmp/pbdisk.img | cut -d: -f1)
truncate -s \$(( 64 + $i ))M /tmp/pbdisk.img; losetup -c "\$LOOP"
sleep 0.5
echo -n "backend: VBD exists, rings: \$(ps -eo comm | grep -c '^[0-9]*\.xvdi-'), resized to \$(( 64 + $i )) MiB; "
EOF
    Q "$FE" <<EOF
ls /sys/bus/xen/devices/ | grep -q '^vbd-51840\$' || echo -n "(no frontend device yet) "
echo vbd-51840 > /sys/bus/xen/drivers_probe
echo 1 > /sys/bus/xen/drivers_autoprobe
for j in \$(seq 1 60); do [ -b /dev/xvdi ] && [ "\$(cat /sys/block/xvdi/size 2>/dev/null)" = "\$(( (64 + $i) * 2048 ))" ] && break; sleep 0.5; done
echo "cycle $i: frontend size \$(cat /sys/block/xvdi/size 2>/dev/null) (expect \$(( (64 + $i) * 2048 )))"
[ -b /dev/xvdi ] && dd if=/dev/xvdi of=/dev/null bs=4k count=1 skip=\$(( (64 + $i - 1) * 256 )) iflag=direct status=none && echo "   read in the new last MiB OK" || echo "   READ FAILED"
EOF
    Q "$BE" <<'EOF'
echo "   backend: $(dmesg | grep -c 'VBD Resize: new size') VBD Resize lines so far; rings: $(ps -eo comm | grep -c '^[0-9]*\.xvdi-')"
EOF
    detach
done
Q "$FE" <<'EOF'
echo 1 > /sys/bus/xen/drivers_autoprobe; cat /sys/bus/xen/drivers_autoprobe
EOF

log "G1: V2: freezer while both rings sleep without a timeout"
attach || exit 1
small_io
sleep 70
Q "$BE" <<'EOF'
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' 10 10 | tail -2
. /root/pb/tr.sh
EOF
freezer G1-v2-idle
small_io
log "G2: V2: freezer while the frontend is doing I/O"
Q "$FE" > "$D/g2-fe.txt" <<'EOF' &
[ -b /dev/xvdi ] || { echo "G2 skipped: no block device"; exit 0; }
max=0; err=0; n=0
for i in $(seq 1 100); do
  s=$(date +%s.%N)
  dd if=/dev/zero of=/dev/xvdi bs=64k count=1 seek=$i oflag=direct status=none || err=$((err+1))
  e=$(date +%s.%N); n=$((n+1))
  max=$(awk -v m=$max -v a=$s -v b=$e 'BEGIN{d=b-a; printf "%.2f", (d>m)?d:m}')
  sleep 0.3
done
echo "G2 frontend: $n writes, errors=$err, slowest write ${max}s"
EOF
sleep 10
freezer G2-v2-busy
wait
cat "$D/g2-fe.txt"
small_io

log "R: V2: 3 detach/attach cycles with I/O"
for i in 1 2 3; do detach; attach; small_io; done

log "H: teardown, unload v2 module, restore stock"
detach
Q "$BE" <<'EOF'
. /root/pb/tr.sh; tr_start xen_vbd_size_poll; sleep 5; tr_stop
echo "size-poll work runs in 5 s with no VBD: $(grep -c xen_vbd_size_poll $T/trace)"; tr_off
for i in 1 2 3 4 5; do rmmod xen_blkback && { echo RMMOD_V2_OK; break; }; sleep 2; done
modprobe xen_blkback && echo "stock restored, has_kick_all=$(grep -c xen_blkif_kick_all /proc/kallsyms)"
losetup -d $(losetup -j /tmp/pbdisk.img | cut -d: -f1)
rm -f /tmp/pbdisk.img
echo "--- backend kernel log, problem lines:"
dmesg | grep -E "BUG:|WARNING:|Oops|Call Trace|refcount_t|schedule_timeout: wrong|blocked for more|unable to handle|general protection" | tail -15
echo "--- end (taint=$(cat /proc/sys/kernel/tainted))"
EOF
Q "$FE" <<'EOF'
echo "--- frontend kernel log, problem lines:"
dmesg | grep -E "BUG:|WARNING:|Oops|Call Trace|I/O error|blocked for more" | tail -10
echo "--- end"
EOF
log done
