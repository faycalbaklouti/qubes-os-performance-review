#!/bin/bash
# Round-2 live test of the xen-blkback idle-wakeup patch (v2), run from dom0.
# Derived from the verifier's verify-platform-fable/orchestrate-verify.sh and
# purge-timing.sh.  Uses ONLY the throwaway qubes pb-platform-1 (block
# backend / driver domain) and pb-platform-2 (frontend), removes them at the
# end; dom0's own blkback is untouched; all test data lives in tmpfs.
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
small_io() {   # one verified burst on each queue
    Q "$FE" <<'EOF'
for c in 0 1; do
  dd if=/dev/urandom of=/tmp/s$c.bin bs=1M count=4 status=none
  taskset -c $c dd if=/tmp/s$c.bin of=/dev/xvdi bs=1M seek=$((c*8)) oflag=direct status=none
  taskset -c $c dd if=/dev/xvdi bs=1M skip=$((c*8)) count=4 iflag=direct status=none | cmp - /tmp/s$c.bin && echo "SMALLIO cpu$c DATA_OK" || echo "SMALLIO cpu$c DATA_MISMATCH"
  rm -f /tmp/s$c.bin
done
EOF
}
purge_timing() {   # $1 label.  Verifier's method: O_DIRECT reads at T, one 4k read per queue at T+5 s
    Q "$BE" <<'EOF'
. /root/pb/tr.sh; tr_start xen_blkbk_unmap_purged_grants xen_blkif_be_int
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
# burst 1 = the 8 MiB reads, burst 2 = the 4k reads 5 s later
b1=\$(grep xen_blkif_be_int \$T/trace | awk '{t=\$4; sub(":","",t); print t}' | awk -v f=\$fe '\$1 < f+2.5' | tail -1)
echo "[$1] frontend events: \$(grep -c xen_blkif_be_int \$T/trace), first \$fe, last of burst 1 \$b1, last \$le"
grep xen_blkbk_unmap_purged_grants \$T/trace | awk -v b1=\$b1 -v le=\$le -v m=$1 '{t=\$4; sub(":","",t); printf "[%s] purge work at %s = end of burst 1 + %.3f s = last event + %.3f s (%s)\n", m, t, t-b1, t-le, \$1}'
echo "[$1] ring thread wake-ups after the last frontend event: \$(grep sched_wakeup: \$T/trace | awk -v le=\$le '{t=\$4; sub(":","",t); if (t>le+0.5) n++} END {print n+0}')"
grep sched_wakeup: \$T/trace | awk -v le=\$le '{t=\$4; sub(":","",t); if (t>le+0.5) {c=\$0; sub(/.*comm=/,"",c); sub(/ pid.*/,"",c); printf "%s@+%.3f ", c, t-le}}' | cut -c1-700; echo
tr_off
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

log "copy helpers + modules to $BE"
tar cz -C "$D" thr-series.py be-measure.sh tr.sh xen-blkback-v2.ko |
    timeout 600 qrexec-client -w 600 -d "$BE" "root:mkdir -p /root/pb && tar xz -C /root/pb && sha256sum /root/pb/*.ko"

log "backend setup (stock xen-blkback from the qube's modules.img)"
Q "$BE" <<'EOF'
uname -r; nproc
truncate -s 64M /tmp/pbdisk.img   # tmpfs: no writes to the lab disk image
losetup -f --show /tmp/pbdisk.img
modprobe xen_blkback 2>/dev/null; lsmod | grep xen_blkback
echo "stock taint=$(cat /proc/sys/kernel/tainted) has_poll=$(grep -c xen_vbd_size_poll /proc/kallsyms)"
grep . /sys/module/xen_blkback/parameters/{max_queues,persistent_grant_unused_seconds,max_persistent_grants,max_buffer_pages}
EOF
sleep 8
qvm-block list "$BE"
dev=$(qvm-block list "$BE" | awk -v b="$BE" '$1 ~ "^"b":loop" {split($1,a,":"); print a[2]; exit}')
[ -n "$dev" ] || { echo "no loop device exported"; exit 1; }

log "A: STOCK: attach, wait 75 s (grants of the initial probe expire), idle 60 s"
attach || exit 1
sleep 75
Q "$BE" <<'EOF'
bash /root/pb/be-measure.sh 60 A-stock-idle
EOF
log "A: STOCK: purge timing"
purge_timing A-stock
detach

log "swap to v2 module"
Q "$BE" <<'EOF'
for i in 1 2 3 4 5; do rmmod xen_blkback && { echo RMMOD_STOCK_OK; break; }; sleep 2; done
insmod /root/pb/xen-blkback-v2.ko && echo INSMOD_V2_OK
echo "v2 taint=$(cat /proc/sys/kernel/tainted) has_poll=$(grep -c xen_vbd_size_poll /proc/kallsyms) has_kick_all=$(grep -c xen_blkif_kick_all /proc/kallsyms)"
EOF

log "B: V2: attach, wait 75 s, idle 60 s, size-poll runs"
attach || exit 1
sleep 75
Q "$BE" <<'EOF'
bash /root/pb/be-measure.sh 60 B-v2-idle
. /root/pb/tr.sh; tr_start xen_vbd_size_poll; sleep 10; tr_stop
echo "size-poll work runs in 10 s (1 VBD attached): $(grep -c xen_vbd_size_poll $T/trace)"; tr_off
EOF

log "C: V2: heavy frontend I/O with checksums (6 x 32 MiB O_DIRECT write + read back, then 2 parallel buffered jobs)"
Q "$FE" <<'EOF'
t0=$(date +%s.%N); ok=0; bad=0
for p in 1 2 3 4 5 6; do
  dd if=/dev/urandom of=/tmp/pat.bin bs=1M count=32 status=none
  ref=$(sha256sum < /tmp/pat.bin | cut -c1-64)
  off=$(( (p % 2) * 32 ))
  dd if=/tmp/pat.bin of=/dev/xvdi bs=1M seek=$off oflag=direct status=none || echo "WRITE ERROR pass $p"
  got=$(dd if=/dev/xvdi bs=1M skip=$off count=32 iflag=direct status=none | sha256sum | cut -c1-64)
  if [ "$ref" = "$got" ]; then ok=$((ok+1)); else bad=$((bad+1)); echo "pass $p MISMATCH $ref $got"; fi
done
for c in 0 1; do dd if=/dev/urandom of=/tmp/par$c.bin bs=1M count=16 status=none; done
for c in 0 1; do taskset -c $c dd if=/tmp/par$c.bin of=/dev/xvdi bs=64k seek=$((c*512)) conv=fsync status=none & done; wait
echo 3 > /proc/sys/vm/drop_caches
for c in 0 1; do
  taskset -c $c dd if=/dev/xvdi bs=64k skip=$((c*512)) count=256 status=none | cmp - /tmp/par$c.bin && ok=$((ok+1)) || { bad=$((bad+1)); echo "parallel job $c MISMATCH"; }
done
t1=$(date +%s.%N)
rm -f /tmp/pat.bin /tmp/par0.bin /tmp/par1.bin
echo "HEAVYIO ok=$ok bad=$bad written=224MiB read=224MiB elapsed=$(awk -v a=$t0 -v b=$t1 'BEGIN{printf "%.1f", b-a}')s"
dmesg | grep -i -E "I/O error|blk_update" | tail -3
EOF

log "D1: V2: ring wakeups for 100 s after the heavy I/O (unused grants expire 60 s after last use)"
Q "$BE" <<'EOF'
bash /root/pb/be-measure.sh 100 D1-v2-after-heavy-io
EOF
log "D2: V2: purge timing"
purge_timing D2-v2

log "P: V2: lowering persistent_grant_unused_seconds to 10 while grants are mapped and the rings sleep"
Q "$BE" <<'EOF'
. /root/pb/tr.sh; tr_start xen_blkbk_unmap_purged_grants xen_blkif_be_int xen_blkif_kick_all
EOF
small_io
Q "$BE" <<'EOF'
. /root/pb/tr.sh
sleep 3
w=$(cut -d' ' -f1 /proc/uptime); echo 10 > /sys/module/xen_blkback/parameters/persistent_grant_unused_seconds
echo "param written at uptime $w"
sleep 25
tr_stop
le=$(grep xen_blkif_be_int $T/trace | tail -1 | awk '{print $4}' | tr -d :)
echo "P: last frontend event $le; kick_all calls: $(grep -c xen_blkif_kick_all $T/trace)"
grep xen_blkbk_unmap_purged_grants $T/trace | awk -v le=$le '{t=$4; sub(":","",t); printf "P: purge work at %s = last event + %.3f s\n", t, t-le}'
echo 60 > /sys/module/xen_blkback/parameters/persistent_grant_unused_seconds
tr_off
EOF

log "F: V2: memory-pressure kick (drop_caches runs the xenbus backend shrinker)"
Q "$BE" <<'EOF'
. /root/pb/tr.sh; tr_start xen_blkif_ring_kick reclaim_memory
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' 20 1 > /root/pb/F.txt &
sleep 6.5; echo 2 > /proc/sys/vm/drop_caches; echo "drop_caches #1 at ~6.5s"
sleep 6; echo 2 > /proc/sys/vm/drop_caches; echo "drop_caches #2 at ~12.5s"
wait; tr_stop; tail -2 /root/pb/F.txt
echo "reclaim_memory calls: $(grep -c ' reclaim_memory' $T/trace)  ring kicks: $(grep -c xen_blkif_ring_kick $T/trace)"
grep xen_blkif_ring_kick $T/trace | awk '{print "   kick", $1, $4}' | head -8
tr_off
EOF

log "E: V2: online resize while the rings sleep (all rings are kicked)"
Q "$BE" <<'EOF'
. /root/pb/tr.sh; tr_start xen_blkif_ring_kick
LOOP=$(losetup -j /tmp/pbdisk.img | cut -d: -f1)
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' 4 1 | tail -2
t0=$(cut -d' ' -f1 /proc/uptime)
truncate -s 96M /tmp/pbdisk.img
losetup -c "$LOOP"
t1=$(cut -d' ' -f1 /proc/uptime)
sleep 3
tr_stop
echo "losetup -c at uptime $t0..$t1; ring kicks: $(grep -c xen_blkif_ring_kick $T/trace) ($(grep xen_blkif_ring_kick $T/trace | awk '{print $1}' | sort | uniq -c | tr '\n' ' '))"
dmesg | grep "VBD Resize" | tail -2
tr_off
EOF
Q "$FE" <<'EOF'
echo "frontend xvdi size now: $(cat /sys/block/xvdi/size) sectors (expect 196608)"
dd if=/dev/urandom of=/tmp/n.bin bs=1M count=8 status=none
dd if=/tmp/n.bin of=/dev/xvdi bs=1M seek=80 oflag=direct status=none && dd if=/dev/xvdi bs=1M skip=80 count=8 iflag=direct status=none | cmp - /tmp/n.bin && echo "NEW AREA (80-88 MiB) DATA_OK" || echo "NEW AREA FAILED"
rm -f /tmp/n.bin
EOF

log "S: V2: reconnect with a pending size change, 10 cycles (rings are published while the size poll kicks)"
for i in $(seq 1 10); do
    Q "$FE" <<'EOF'
echo vbd-51840 > /sys/bus/xen/drivers/vbd/unbind && echo -n "unbound "
EOF
    Q "$BE" <<EOF
LOOP=\$(losetup -j /tmp/pbdisk.img | cut -d: -f1)
truncate -s \$(( 96 + $i ))M /tmp/pbdisk.img; losetup -c "\$LOOP"
sleep 0.5; echo -n "resized to \$(( 96 + $i )) MiB with no rings; "
EOF
    Q "$FE" <<EOF
echo vbd-51840 > /sys/bus/xen/drivers/vbd/bind
for j in \$(seq 1 40); do [ -b /dev/xvdi ] && [ "\$(cat /sys/block/xvdi/size 2>/dev/null)" = "\$(( (96 + $i) * 2048 ))" ] && break; sleep 0.25; done
echo "cycle $i: frontend size \$(cat /sys/block/xvdi/size 2>/dev/null) (expect \$(( (96 + $i) * 2048 )))"
dd if=/dev/xvdi of=/dev/null bs=4k count=1 skip=\$(( (96 + $i - 1) * 256 )) iflag=direct status=none && echo "   read in the new last MiB OK" || echo "   READ FAILED"
EOF
done

log "G1: V2: freezer with idle rings; wait 70 s first so the grants are gone"
sleep 70
Q "$BE" <<'EOF'
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' 5 5 | tail -2
EOF
freezer G1-v2-idle
small_io
log "G2: V2: freezer while the frontend is doing I/O"
Q "$FE" > "$D/g2-fe.txt" <<'EOF' &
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
modprobe xen_blkback && echo "stock restored, has_poll=$(grep -c xen_vbd_size_poll /proc/kallsyms)"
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
