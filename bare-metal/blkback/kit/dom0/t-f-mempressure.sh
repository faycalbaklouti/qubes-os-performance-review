#!/usr/bin/env bash
# (f) Memory pressure in dom0 while the rings are idle and while qubes do I/O.
# Usage: t-f-mempressure.sh --label L [--reserve-mib 384] [--hold 30] [--io-qubes "bbtest-01 bbtest-02"]
# Phase 1: drop_caches=2 twice runs the xenbus backend shrinker (reclaim_memory).
# Phase 2: a capped allocator (oom_score_adj 1000, cgroup MemoryMax) takes dom0
# MemAvailable minus --reserve-mib for --hold seconds; kswapd reclaim calls the
# shrinker. Afterwards the rings must go idle again (no kick storm).
set -euo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

RESERVE=384 HOLD=30 IOQ="$PREFIX-01 $PREFIX-02" LABEL=
while [ $# -gt 0 ]; do
	case $1 in
	--label) LABEL=$2 ;;
	--reserve-mib) RESERVE=$2 ;;
	--hold) HOLD=$2 ;;
	--io-qubes) IOQ=$2 ;;
	*) die "unknown option $1" ;;
	esac
	shift 2
done
begin_test mempressure
alloc_pid=
test_cleanup() {
	[ -n "$alloc_pid" ] && kill "$alloc_pid" 2> /dev/null || true
	trace_restore
}
read -r -a ioq <<< "$IOQ"
for q in "${ioq[@]}"; do create_kit_qube "$q" "$([ "$q" = "$PREFIX-01" ] && echo 4 || echo 1)"; done
start_and_wait "${ioq[@]}"
log "settling 90 s so that the boot I/O grants expire and the rings go idle"
nap 90
traced=yes
trace_begin reclaim_memory xen_blkif_ring_kick || traced=no

log "phase 1: drop_caches=2 twice, 6 s apart, rings idle"
snap_rings "$OUT/dc.t0.rings"
cp "$PROC/vmstat" "$OUT/dc.t0.vmstat"
nap 4
echo 2 > "$PROC/sys/vm/drop_caches"
nap 6
echo 2 > "$PROC/sys/vm/drop_caches"
nap 4
snap_rings "$OUT/dc.t1.rings"
read -r n1 r1 <<< "$(ring_rate "$OUT/dc.t0.rings" "$OUT/dc.t1.rings")"
if [ "$traced" = yes ]; then
	cp "$TRACEFS/trace" "$OUT/dc.trace"
	: > "$TRACEFS/trace"
fi
result "phase=drop_caches rings=$n1 ring_wakeups_per_s=$r1 reclaim_memory_calls=$( [ "$traced" = yes ] && trace_count "$OUT/dc.trace" reclaim_memory || echo untraced) ring_kicks=$( [ "$traced" = yes ] && trace_count "$OUT/dc.trace" xen_blkif_ring_kick || echo untraced)"

avail=$(awk '/^MemAvailable/ { print int($2 / 1024) }' "$PROC/meminfo")
take=$((avail - RESERVE))
[ "$take" -ge 256 ] || die "MemAvailable ${avail} MiB leaves less than 256 MiB above the ${RESERVE} MiB reserve"
log "phase 2: allocate ${take} MiB of ${avail} MiB available for ${HOLD}s, with I/O in ${IOQ}"
cp "$PROC/meminfo" "$OUT/mp.t0.meminfo"
cp "$PROC/vmstat" "$OUT/mp.t0.vmstat"
snap_rings "$OUT/mp.t0.rings"
systemd-run --scope --quiet -p MemoryMax=$((take + 64))M -p MemorySwapMax=0 \
	python3 -c 'import sys, time
open("/proc/self/oom_score_adj", "w").write("1000")
n = int(sys.argv[1]) << 20
b = bytearray(n)
for i in range(0, n, 4096):
    b[i] = 1
time.sleep(int(sys.argv[2]))' "$take" "$(awk -v s="$HOLD" -v k="$TIME_SCALE" 'BEGIN { printf "%d", s * k < 1 ? 1 : s * k }')" > "$OUT/allocator.txt" 2>&1 &
alloc_pid=$!
nap 3
for q in "${ioq[@]}"; do
	(rc=0; qrun "$q" 'bash -s 32' < "$BB/qube/io-check.sh" > "$OUT/io-$q.txt" 2>&1 || rc=$?; echo "rc=$rc" >> "$OUT/io-$q.txt") &
done
wait "$alloc_pid" || log "allocator exit status $? (killed by the cgroup or the OOM killer counts as pressure reached)"
alloc_pid=
wait
snap_rings "$OUT/mp.t1.rings"
cp "$PROC/meminfo" "$OUT/mp.t1.meminfo"
cp "$PROC/vmstat" "$OUT/mp.t1.vmstat"
[ "$traced" = yes ] && cp "$TRACEFS/trace" "$OUT/mp.trace"
ok=$(cat "$OUT"/io-*.txt | sed -n 's/^IO-RESULT ok=\([0-9]*\).*/\1/p' | paste -sd+ | bc)
bad=$(cat "$OUT"/io-*.txt | sed -n 's/^IO-RESULT ok=[0-9]* bad=\([0-9]*\).*/\1/p' | paste -sd+ | bc)
scanned=$(awk 'FNR == NR { a[$1] = $2; next } $1 == "slabs_scanned" || $1 ~ /^pgscan_kswapd/ { printf "%s=%d ", $1, $2 - a[$1] }' "$OUT/mp.t0.vmstat" "$OUT/mp.t1.vmstat")
result "phase=pressure take_mib=$take io_ok=${ok:-0} io_bad=${bad:-0} reclaim_memory_calls=$( [ "$traced" = yes ] && trace_count "$OUT/mp.trace" reclaim_memory || echo untraced) ring_kicks=$( [ "$traced" = yes ] && trace_count "$OUT/mp.trace" xen_blkif_ring_kick || echo untraced) $scanned"
trace_restore

log "phase 3: 60 s later, 30 s ring sample (expect the idle rate again)"
nap 60
snap_rings "$OUT/after.t0.rings"
nap 30
snap_rings "$OUT/after.t1.rings"
read -r n3 r3 <<< "$(ring_rate "$OUT/after.t0.rings" "$OUT/after.t1.rings")"
result "phase=after rings=$n3 ring_wakeups_per_s=$r3"
[ "${bad:-1}" = 0 ]
