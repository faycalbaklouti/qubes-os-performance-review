#!/bin/bash
# dom0 orchestrator, round-2 verifier run (anthropic/claude-fable-5-2, tag fable-r2).
# Tests xen-blkback v2 (commit fd910e3) against a hostile userspace frontend, using ONLY the
# throwaway qubes pb-verify-pf1 (block backend) and pb-verify-pf2 (frontend). dom0's own
# blkback is untouched. All test data lives in tmpfs inside the qubes.
set -u
BE=pb-verify-pf1; FE=pb-verify-pf2
D=/tmp/pb-verify-r2
Q() { local vm=$1; shift; timeout 900 qrexec-client -w 600 -d "$vm" "root:bash -s" "$@"; }
log() { echo; echo "### $(date -u +%FT%TZ) $*"; }
dev=""
cleanup() {
    log "cleanup: removing $BE $FE"
    qvm-block detach "$FE" "$BE:$dev" 2>/dev/null
    qvm-kill "$FE" 2>/dev/null; qvm-kill "$BE" 2>/dev/null
    sleep 5
    qvm-remove -f "$FE" "$BE"
    echo "pb-verify qubes left: $(qvm-ls --raw-data --fields NAME | grep -c pb-verify-pf)"
    log "cleanup done"
}
trap cleanup EXIT
problems() {   # $1 label
    Q "$BE" <<EOF
echo "--- backend kernel log, problem lines so far ($1):"
dmesg | grep -i -E "BUG:|WARNING:|Oops|refcount|hung task|unable to handle|general protection|KFENCE|schedule_timeout: wrong|list_add|list_del|corrupt|blkback.*(err|fail)" | tail -12
echo "--- end (taint=\$(cat /proc/sys/kernel/tainted))"
EOF
}
freezer() {  # $1 label
    Q "$BE" <<EOF
m0=\$(dmesg | wc -l)
echo freezer > /sys/power/pm_test
t0=\$(date +%s.%N); echo freeze > /sys/power/state; rc=\$?; t1=\$(date +%s.%N)
echo none > /sys/power/pm_test
echo "FREEZER $1: rc=\$rc elapsed=\$(awk -v a=\$t0 -v b=\$t1 'BEGIN{printf "%.2f", b-a}')s"
dmesg | tail -n +\$((m0+1)) | grep -i -E "Freezing|refusing|PM: suspend|task:|xen_blkif_schedule|kthread\+" | head -14
EOF
}
bogus() {    # $1 label: bogus ring index, then freezer + kicks while the ring thread is parked
    log "$1: frontend sends a bogus ring index (req_prod +1000), ring thread parks; then freezer on the backend"
    Q "$FE" > "$D/bogus-fe.txt" 2>&1 <<'EOF' &
python3 /root/pb/ufront.py bogus 45
EOF
    sleep 7
    Q "$BE" <<'EOF'
dmesg | grep -i "bogus ring" | tail -1
echo "ring threads: $(ps -eo stat,comm | awk '$2 ~ /^[0-9]+\.xvd/ {printf "%s(%s) ", $2, $1}')"
EOF
    freezer "$1"
    if [ "$2" = v2 ]; then
        Q "$BE" <<'EOF'
. /root/pb/tr.sh; P=/sys/module/xen_blkback/parameters
LOOP=$(losetup -j /tmp/pbdisk.img | cut -d: -f1)
tr_start xen_blkif_ring_kick xen_blkif_kick_all xen_vbd_size_poll
echo 10 > $P/persistent_grant_unused_seconds
truncate -s +1M /tmp/pbdisk.img; losetup -c "$LOOP"
sleep 3; tr_stop
echo "parked ring, 3 s after a parameter write and a resize: kick_all=$(grep -c ' xen_blkif_kick_all' $T/trace) size-poll runs=$(grep -c ' xen_vbd_size_poll' $T/trace) ring kicks=$(grep -c ' xen_blkif_ring_kick' $T/trace) 'VBD Resize' lines since: $(dmesg | tail -20 | grep -c 'VBD Resize')"
tr_off
EOF
    fi
    wait
    cat "$D/bogus-fe.txt"
}
stagger() {  # $1 label
    log "$1: 40 grants used 8 ms apart, then idle (unused timeout 10 s): how often is the unmap work run?"
    Q "$BE" > "$D/w.txt" 2>&1 <<EOF &
bash /root/pb/watch.sh $1 18 14
EOF
    sleep 1
    Q "$FE" <<'EOF'
python3 /root/pb/ufront.py stagger 40 8 14
EOF
    wait
    cat "$D/w.txt"
}

log "create throwaway qubes"
for vm in $BE $FE; do
    qvm-create --class AppVM --label red --template fedora-44-xfce "$vm" || exit 1
    qvm-prefs "$vm" memory 400; qvm-prefs "$vm" maxmem 1500; qvm-prefs "$vm" netvm ''
done
qvm-start "$BE" || exit 1
qvm-start "$FE" || exit 1
log "qubes started"; xl list | grep pb-verify

log "copy helpers + module to $BE, frontend tool to $FE"
tar cz -C "$D" thr-series.py tr.sh watch.sh xen-blkback-v2.ko |
    timeout 600 qrexec-client -w 600 -d "$BE" "root:mkdir -p /root/pb && tar xz -C /root/pb && sha256sum /root/pb/*.ko"
tar cz -C "$D" ufront.py |
    timeout 600 qrexec-client -w 600 -d "$FE" "root:mkdir -p /root/pb && tar xz -C /root/pb && ls /root/pb /dev/xen | tr '\n' ' '"

log "backend setup (stock xen-blkback from the qube's modules.img)"
Q "$BE" <<'EOF'
uname -r; nproc
truncate -s 64M /tmp/pbdisk.img
losetup -f --show /tmp/pbdisk.img
modprobe xen_blkback 2>/dev/null
echo "stock srcversion $(cat /sys/module/xen_blkback/srcversion) taint=$(cat /proc/sys/kernel/tainted)"
echo 10 > /sys/module/xen_blkback/parameters/persistent_grant_unused_seconds
grep . /sys/module/xen_blkback/parameters/{max_queues,persistent_grant_unused_seconds,max_persistent_grants,max_buffer_pages}
EOF
Q "$FE" <<'EOF'
echo 0 > /sys/bus/xen/drivers_autoprobe; echo "frontend: xen bus autoprobe $(cat /sys/bus/xen/drivers_autoprobe) (blkfront will not bind; the userspace frontend drives the device)"
EOF
sleep 8
dev=$(qvm-block list "$BE" | awk -v b="$BE" '$1 ~ "^"b":loop" {split($1,a,":"); print a[2]; exit}')
[ -n "$dev" ] || { echo "no loop device exported"; qvm-block list "$BE"; exit 1; }

log "STOCK: attach $BE:$dev -> $FE"
qvm-block attach "$FE" "$BE:$dev" || exit 1
sleep 3
stagger S1-stock
bogus S2-stock stock
problems after-stock
t0=$(date +%s.%N); qvm-block detach "$FE" "$BE:$dev"; echo "detach rc=$? in $(awk -v a=$t0 -v b=$(date +%s.%N) 'BEGIN{printf "%.1f", b-a}') s"
sleep 5

log "swap to the v2 module"
Q "$BE" <<'EOF'
for i in 1 2 3 4 5; do rmmod xen_blkback && { echo RMMOD_STOCK_OK; break; }; sleep 2; done
insmod /root/pb/xen-blkback-v2.ko && echo INSMOD_V2_OK
echo "v2 srcversion $(cat /sys/module/xen_blkback/srcversion) taint=$(cat /proc/sys/kernel/tainted) kick_all symbol: $(grep -c ' xen_blkif_kick_all' /proc/kallsyms)"
echo 10 > /sys/module/xen_blkback/parameters/persistent_grant_unused_seconds
EOF

log "V1: v2 with the normal Linux frontend: attach, verified I/O, 30 s idle"
Q "$FE" <<'EOF'
echo 1 > /sys/bus/xen/drivers_autoprobe
EOF
qvm-block attach "$FE" "$BE:$dev" || exit 1
Q "$FE" <<'EOF'
for i in $(seq 1 60); do [ -b /dev/xvdi ] && break; sleep 1; done
[ -b /dev/xvdi ] && echo "xvdi present, $(cat /sys/block/xvdi/size) sectors, queues=$(ls /sys/block/xvdi/mq | wc -l)" || { echo "XVDI MISSING"; exit; }
ok=0; bad=0
for c in 0 1; do
  dd if=/dev/urandom of=/tmp/s$c.bin bs=1M count=16 status=none
  taskset -c $c dd if=/tmp/s$c.bin of=/dev/xvdi bs=1M seek=$((c*24)) oflag=direct status=none
  taskset -c $c dd if=/dev/xvdi bs=1M skip=$((c*24)) count=16 iflag=direct status=none | cmp - /tmp/s$c.bin && ok=$((ok+1)) || bad=$((bad+1))
  rm -f /tmp/s$c.bin
done
echo "LINUX-FRONTEND I/O: 2 x 16 MiB written and read back, ok=$ok bad=$bad"
EOF
sleep 13
Q "$BE" <<'EOF'
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' 30 30 | grep '^#'
EOF
Q "$FE" <<'EOF'
v=$(basename "$(readlink -f /sys/block/xvdi/device)")
echo 0 > /sys/bus/xen/drivers_autoprobe
echo "$v" > /sys/bus/xen/drivers/vbd/unbind && echo "blkfront unbound from $v (autoprobe $(cat /sys/bus/xen/drivers_autoprobe)); from here on the userspace frontend reconnects to the same backend device"
EOF
sleep 2

log "V2: 100 reconnect cycles with 1, 2, 1, 2, (4: refused) rings + verified I/O, while the backend is hammered with parameter writes (kick_all), drop_caches (reclaim_memory) and online resizes (size poll)"
Q "$BE" > "$D/stress.txt" 2>&1 <<'EOF' &
P=/sys/module/xen_blkback/parameters; T=/sys/kernel/tracing
LOOP=$(losetup -j /tmp/pbdisk.img | cut -d: -f1)
r0=$(dmesg | grep -c 'VBD Resize: new')
end=$((SECONDS+45))
( n=0; while [ $SECONDS -lt $end ]; do echo 10 > $P/persistent_grant_unused_seconds; echo 1024 > $P/max_buffer_pages; n=$((n+2)); done; echo "parameter writes: $n" ) &
( n=0; while [ $SECONDS -lt $end ]; do echo 2 > /proc/sys/vm/drop_caches; n=$((n+1)); sleep 0.1; done; echo "drop_caches: $n" ) &
( n=0; while [ $SECONDS -lt $end ]; do truncate -s +1M /tmp/pbdisk.img; losetup -c "$LOOP"; n=$((n+1)); sleep 0.3; done; echo "resizes: $n" ) &
wait
echo "'VBD Resize' lines logged during the stress: $(( $(dmesg | grep -c 'VBD Resize: new') - r0 )); backing file now $(( $(stat -c %s /tmp/pbdisk.img) / 1048576 )) MiB (sparse, tmpfs)"
EOF
sleep 1
t0=$(date +%s.%N)
Q "$FE" <<'EOF'
python3 /root/pb/ufront.py cycle 100 0
EOF
echo "100 cycles took $(awk -v a=$t0 -v b=$(date +%s.%N) 'BEGIN{printf "%.1f", b-a}') s (stress runs for 45 s)"
wait
cat "$D/stress.txt"
problems after-V2

log "V3: reconnect with 2 rings, verified I/O, 25 s idle with grants mapped (timeout 10 s), I/O again"
Q "$BE" > "$D/w.txt" 2>&1 <<'EOF' &
bash /root/pb/watch.sh V3-v2-idle 31 14
EOF
sleep 1
Q "$FE" <<'EOF'
python3 /root/pb/ufront.py cycle 0 25
EOF
wait; cat "$D/w.txt"

stagger V4-v2

log "V5: frontend stops responding mid-I/O (32 writes in flight, never reads a response, then dies without closing)"
Q "$BE" > "$D/w.txt" 2>&1 <<'EOF' &
bash /root/pb/watch.sh V5-v2-stall 19 14
EOF
sleep 1
Q "$FE" <<'EOF'
python3 /root/pb/ufront.py stall 15
EOF
wait; cat "$D/w.txt"
Q "$BE" <<'EOF'
echo "after the frontend died: ring threads: $(ps -eo stat,comm | awk '$2 ~ /^[0-9]+\.xvd/ {printf "%s(%s) ", $2, $1}')"
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' 5 5 | grep '^# per'
EOF

bogus V6-v2 v2
problems after-V6

log "V7: flood on 2 rings, then the frontend qube is killed mid-I/O"
Q "$FE" > "$D/flood-fe.txt" 2>&1 <<'EOF' &
python3 /root/pb/ufront.py flood
EOF
sleep 6
Q "$BE" <<'EOF'
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' 2 2 | grep '^# per'
EOF
t0=$(date +%s.%N); qvm-kill "$FE"; echo "qvm-kill $FE rc=$? in $(awk -v a=$t0 -v b=$(date +%s.%N) 'BEGIN{printf "%.1f", b-a}') s"
wait
tail -3 "$D/flood-fe.txt"
sleep 6
Q "$BE" <<'EOF'
. /root/pb/tr.sh
echo "ring threads after the kill: '$(ps -eo comm | grep -E '^[0-9]+\.xvd' | tr '\n' ' ')' (expect none)"
ls /sys/bus/xen-backend/devices/ | grep -c vbd | sed 's/^/backend vbd devices left: /'
tr_start xen_vbd_size_poll; sleep 5; tr_stop
echo "size-poll work runs in 5 s with no VBD: $(grep -c xen_vbd_size_poll $T/trace)"; tr_off
for i in 1 2 3 4 5; do rmmod xen_blkback && { echo RMMOD_V2_OK; break; }; sleep 2; done
echo "xen_blkback still loaded: $(grep -c '^xen_blkback' /proc/modules)"
modprobe xen_blkback && echo "stock restored: $(cat /sys/module/xen_blkback/srcversion)"
losetup -d $(losetup -j /tmp/pbdisk.img | cut -d: -f1); rm -f /tmp/pbdisk.img
EOF
problems final
log done
