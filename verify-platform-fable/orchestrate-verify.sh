#!/bin/bash
# dom0 orchestrator (verifier re-run, derived from platform/scripts/orchestrate-2qube.sh):
# cross-domain test of the patched xen-blkback using ONLY the throwaway qubes
# pb-verify-pf1 (block backend / driver domain) and pb-verify-pf2 (frontend).
# dom0's own blkback is untouched; all test data lives in tmpfs inside the qubes.
set -u
BE=pb-verify-pf1; FE=pb-verify-pf2
D=/tmp/pb-verify-pf
Q() { local vm=$1; shift; timeout 1500 qrexec-client -w 600 -d "$vm" "root:bash -s" "$@"; }
log() { echo; echo "### $(date -u +%FT%TZ) $*"; }
dev=""
cleanup() {
    log "cleanup: removing $BE $FE"
    qvm-block detach "$FE" "$BE:$dev" 2>/dev/null
    qvm-kill "$FE" 2>/dev/null; qvm-kill "$BE" 2>/dev/null
    sleep 5
    qvm-remove -f "$FE" "$BE"
    qvm-ls --raw-data --fields NAME | grep -c pb-verify-pf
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
small_io() {   # one burst on each queue, verified
    Q "$FE" <<'EOF'
for c in 0 1; do
  dd if=/dev/urandom of=/tmp/s$c.bin bs=1M count=4 status=none
  taskset -c $c dd if=/tmp/s$c.bin of=/dev/xvdi bs=1M seek=$((c*8)) oflag=direct status=none
  taskset -c $c dd if=/dev/xvdi bs=1M skip=$((c*8)) count=4 iflag=direct status=none | cmp - /tmp/s$c.bin && echo "SMALLIO cpu$c DATA_OK" || echo "SMALLIO cpu$c DATA_MISMATCH"
  rm -f /tmp/s$c.bin
done
EOF
}
pgstat() {   # print the per-ring persistent grant count (log_stats line) once
    Q "$BE" <<'EOF'
echo 1 > /sys/module/xen_blkback/parameters/log_stats
EOF
    Q "$FE" <<'EOF'
for c in 0 1; do taskset -c $c dd if=/dev/xvdi of=/dev/null bs=4k count=1 skip=$((c*2048+5)) iflag=direct status=none; done
EOF
    Q "$BE" <<EOF
sleep 1
echo 0 > /sys/module/xen_blkback/parameters/log_stats
echo "PGSTAT $1 (uptime \$(cut -d' ' -f1 /proc/uptime)):"; dmesg | grep 'pg:' | tail -2
EOF
}
purge_watch() {   # $1 label: small I/O, then watch when the grants are purged
    Q "$BE" <<'EOF'
. /root/pb/tr.sh; tr_start xen_blkbk_unmap_purged_grants xen_blkif_be_int xen_blkif_ring_kick
EOF
    small_io
    pgstat "$1-before"
    Q "$BE" <<EOF
. /root/pb/tr.sh
python3 /root/pb/thr-series.py '^[0-9]+\\.xvd' 100 5
tr_stop
echo "TRACE $1: last frontend event: \$(grep xen_blkif_be_int \$T/trace | tail -1 | awk '{print \$4}')  events: \$(grep -c xen_blkif_be_int \$T/trace)"
echo "TRACE $1: purge work runs:"; grep xen_blkbk_unmap_purged_grants \$T/trace | awk '{print "   ", \$1, \$4, \$5}'
echo "TRACE $1: ring kicks: \$(grep -c xen_blkif_ring_kick \$T/trace)"
tr_off
EOF
    pgstat "$1-after"
}
freezer() {  # $1 label
    Q "$BE" <<EOF
echo freezer > /sys/power/pm_test
t0=\$(date +%s.%N); echo freeze > /sys/power/state; rc=\$?; t1=\$(date +%s.%N)
echo none > /sys/power/pm_test
echo "FREEZER $1: rc=\$rc elapsed=\$(awk -v a=\$t0 -v b=\$t1 'BEGIN{printf "%.2f", b-a}')s"
dmesg | grep -i -E "Freezing|refusing|PM: suspend|suspend debug" | tail -6
EOF
}

log "create throwaway qubes"
for vm in $BE $FE; do
    qvm-create --class AppVM --label red --template fedora-44-xfce "$vm" || exit 1
    qvm-prefs "$vm" memory 400; qvm-prefs "$vm" maxmem 1500; qvm-prefs "$vm" netvm ''
done
qvm-start "$BE" || exit 1
qvm-start "$FE" || exit 1
log "qubes started"; xl list | grep pb-verify

log "copy helpers + modules to $BE"
tar cz -C "$D" thr-series.py be-measure.sh tr.sh xen-blkback-orig.ko xen-blkback-patched.ko |
    timeout 600 qrexec-client -w 600 -d "$BE" "root:mkdir -p /root/pb && tar xz -C /root/pb && sha256sum /root/pb/*.ko"

log "backend setup (stock xen-blkback from the qube's modules.img)"
Q "$BE" <<'EOF'
uname -r; nproc
truncate -s 64M /tmp/pbdisk.img   # tmpfs: no writes to the lab disk image
losetup -f --show /tmp/pbdisk.img
modprobe xen_blkback 2>/dev/null; lsmod | grep xen_blkback
echo "stock srcversion $(cat /sys/module/xen_blkback/srcversion) taint=$(cat /proc/sys/kernel/tainted)"
grep . /sys/module/xen_blkback/parameters/{max_queues,persistent_grant_unused_seconds,max_persistent_grants,max_buffer_pages,buffer_squeeze_duration_ms}
ls /sys/kernel/tracing/set_ftrace_filter /sys/power/pm_test
EOF
sleep 8
qvm-block list "$BE"
dev=$(qvm-block list "$BE" | awk -v b="$BE" '$1 ~ "^"b":loop" {split($1,a,":"); print a[2]; exit}')
[ -n "$dev" ] || { echo "no loop device exported"; exit 1; }

log "A1: STOCK module, idle ring, 60 s"
attach || exit 1
Q "$BE" <<'EOF'
bash /root/pb/be-measure.sh 60 A1-stock-idle
EOF
log "A2: STOCK: small I/O then watch persistent grant purge"
purge_watch A2-stock
log "A3: STOCK: freezer control"
freezer A3-stock
detach

log "swap to PATCHED module"
Q "$BE" <<'EOF'
for i in 1 2 3 4 5; do rmmod xen_blkback && { echo RMMOD_STOCK_OK; break; }; sleep 2; done
insmod /root/pb/xen-blkback-patched.ko && echo INSMOD_PATCHED_OK
echo "patched srcversion $(cat /sys/module/xen_blkback/srcversion) taint=$(cat /proc/sys/kernel/tainted)"
dmesg | tail -2
EOF

log "B1: PATCHED module, idle ring, 60 s"
attach || exit 1
Q "$BE" <<'EOF'
bash /root/pb/be-measure.sh 60 B1-patched-idle
. /root/pb/tr.sh; tr_start xen_vbd_size_poll; sleep 10; tr_stop
echo "size-poll work runs in 10 s (1 VBD attached): $(grep -c xen_vbd_size_poll $T/trace)"; tr_off
EOF

log "C: PATCHED: heavy frontend I/O with checksums (6 x 32 MiB write + read back, O_DIRECT, then 2 parallel buffered jobs)"
Q "$FE" <<'EOF'
t0=$(date +%s.%N); ok=0; bad=0
for p in 1 2 3 4 5 6; do
  dd if=/dev/urandom of=/tmp/pat.bin bs=1M count=32 status=none
  ref=$(sha256sum < /tmp/pat.bin | cut -c1-64)
  off=$(( (p % 2) * 32 ))
  dd if=/tmp/pat.bin of=/dev/xvdi bs=1M seek=$off oflag=direct status=none || echo "WRITE ERROR pass $p"
  got=$(dd if=/dev/xvdi bs=1M skip=$off count=32 iflag=direct status=none | sha256sum | cut -c1-64)
  if [ "$ref" = "$got" ]; then ok=$((ok+1)); echo "pass $p off ${off}M sha256 $got OK"; else bad=$((bad+1)); echo "pass $p MISMATCH $ref $got"; fi
done
# two parallel buffered writers, one per vCPU/queue, 16 MiB each, then drop cache and verify
for c in 0 1; do dd if=/dev/urandom of=/tmp/par$c.bin bs=1M count=16 status=none; done
for c in 0 1; do taskset -c $c dd if=/tmp/par$c.bin of=/dev/xvdi bs=64k seek=$((c*512)) conv=fsync status=none & done; wait
echo 3 > /proc/sys/vm/drop_caches
for c in 0 1; do
  taskset -c $c dd if=/dev/xvdi bs=64k skip=$((c*512)) count=256 status=none | cmp - /tmp/par$c.bin && { ok=$((ok+1)); echo "parallel job $c OK"; } || { bad=$((bad+1)); echo "parallel job $c MISMATCH"; }
done
t1=$(date +%s.%N)
rm -f /tmp/pat.bin /tmp/par0.bin /tmp/par1.bin
echo "HEAVYIO ok=$ok bad=$bad written=224MiB read=224MiB elapsed=$(awk -v a=$t0 -v b=$t1 'BEGIN{printf "%.1f", b-a}')s"
dmesg | grep -i -E "xvdi|I/O error|blk_update" | tail -3
EOF

log "D1: PATCHED: ring wakeups for 100 s after the heavy I/O (grants expire ~60 s after last use)"
Q "$BE" <<'EOF'
bash /root/pb/be-measure.sh 100 D1-patched-after-heavy-io
EOF
log "D2: PATCHED: small I/O then watch persistent grant purge"
purge_watch D2-patched

log "F: PATCHED: memory-pressure kick (free page pool is non-empty after the purge; drop_caches runs the xenbus backend shrinker)"
Q "$BE" <<'EOF'
. /root/pb/tr.sh; tr_start xen_blkif_ring_kick reclaim_memory
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' 20 1 > /root/pb/F.txt &
sleep 6.5; echo 2 > /proc/sys/vm/drop_caches; echo "drop_caches #1 at ~6.5s"
sleep 6; echo 2 > /proc/sys/vm/drop_caches; echo "drop_caches #2 at ~12.5s"
wait; tr_stop; cat /root/pb/F.txt
echo "reclaim_memory calls: $(grep -c ' reclaim_memory' $T/trace)  ring kicks: $(grep -c xen_blkif_ring_kick $T/trace)"
grep xen_blkif_ring_kick $T/trace | awk '{print "   kick", $1, $4}' | head -12
tr_off
EOF

log "E: PATCHED: online resize while the ring sleeps"
Q "$BE" <<'EOF'
LOOP=$(losetup -j /tmp/pbdisk.img | cut -d: -f1)
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' 4 1 | tail -3
t0=$(cut -d' ' -f1 /proc/uptime)
truncate -s 96M /tmp/pbdisk.img
losetup -c "$LOOP"
t1=$(cut -d' ' -f1 /proc/uptime)
sleep 3
echo "losetup -c at uptime $t0..$t1"
dmesg | grep "VBD Resize" | tail -2
EOF
Q "$FE" <<'EOF'
echo "frontend xvdi size now: $(cat /sys/block/xvdi/size) sectors (expect 196608)"
dd if=/dev/urandom of=/tmp/n.bin bs=1M count=8 status=none
dd if=/tmp/n.bin of=/dev/xvdi bs=1M seek=80 oflag=direct status=none && dd if=/dev/xvdi bs=1M skip=80 count=8 iflag=direct status=none | cmp - /tmp/n.bin && echo "NEW AREA (80-88 MiB) DATA_OK" || echo "NEW AREA FAILED"
rm -f /tmp/n.bin
EOF

log "G1: PATCHED: freezer with idle rings (sleeping without timeout); wait 70 s first so the grants are gone"
sleep 70
Q "$BE" <<'EOF'
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' 5 5 | tail -2
EOF
freezer G1-patched-idle
small_io
log "G2: PATCHED: freezer while the frontend is doing I/O (requests must survive the freeze)"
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
freezer G2-patched-busy
wait
cat "$D/g2-fe.txt"
small_io

log "R: PATCHED: 3 detach/attach cycles with I/O"
for i in 1 2 3; do detach; attach; small_io; done

log "H: teardown, unload patched module, restore stock"
detach
Q "$BE" <<'EOF'
. /root/pb/tr.sh; tr_start xen_vbd_size_poll; sleep 5; tr_stop
echo "size-poll work runs in 5 s with no VBD: $(grep -c xen_vbd_size_poll $T/trace)"; tr_off
for i in 1 2 3 4 5; do rmmod xen_blkback && { echo RMMOD_PATCHED_OK; break; }; sleep 2; done
grep -c xen_blkback /proc/modules
modprobe xen_blkback && echo "stock restored: $(cat /sys/module/xen_blkback/srcversion)"
losetup -d $(losetup -j /tmp/pbdisk.img | cut -d: -f1)
rm -f /tmp/pbdisk.img
echo "--- backend kernel log (problems only):"
dmesg | grep -i -E "BUG|WARNING|Oops|refcount|hung|call trace|unable to handle|blkback.*(err|fail)" | tail -15
echo "--- end (taint=$(cat /proc/sys/kernel/tainted))"
EOF
Q "$FE" <<'EOF'
echo "--- frontend kernel log (problems only):"
dmesg | grep -i -E "BUG|WARNING|Oops|I/O error|hung|call trace" | tail -10
echo "--- end"
EOF
log done
