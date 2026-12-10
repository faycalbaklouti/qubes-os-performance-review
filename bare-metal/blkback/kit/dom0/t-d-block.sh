#!/usr/bin/env bash
# (d) qvm-block attach/detach of a dom0 loop device, with verified I/O.
# Usage: t-d-block.sh --label L [--qube bbtest-01] [--cycles 10] [--mib 256]
# Each cycle: attach, write a random pattern per vCPU with O_DIRECT in the qube,
# compare the qube's checksum with dom0's checksum of the loop device, check the
# ring count, detach, check that the rings and the backend node are gone.
set -euo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

Q=$PREFIX-01 CYCLES=10 MIB=256 LABEL=
while [ $# -gt 0 ]; do
	case $1 in
	--label) LABEL=$2 ;;
	--qube) Q=$2 ;;
	--cycles) CYCLES=$2 ;;
	--mib) MIB=$2 ;;
	*) die "unknown option $1" ;;
	esac
	shift 2
done
begin_test block
loop=
test_cleanup() {
	if [ -n "$loop" ]; then
		qvm-block detach "$Q" "dom0:$loop" 2> /dev/null || true
		loop_remove "$loop"
	fi
}
create_kit_qube "$Q" 4
start_and_wait "$Q"
dom=$(domid_of "$Q")
loop=$(loop_create blk "$MIB")
wait_dom0_block "$loop" || die "dom0:$loop never showed up in qvm-block list"
good=0
bad=0
for c in $(seq 1 "$CYCLES"); do
	before=$(qrun "$Q" 'ls /sys/block' | tr '\n' ' ')
	ta=$EPOCHREALTIME
	qvm-block attach "$Q" "dom0:$loop"
	dev=
	for _ in $(seq 1 100); do
		dev=$(qrun "$Q" 'ls /sys/block' | tr '\n' ' ' | tr ' ' '\n' | grep -vxF -f <(echo "$before" | tr ' ' '\n' | grep .) | grep '^xvd' | head -1 || true)
		[ -n "$dev" ] && break
		nap 0.2
	done
	t_att=$(awk -v a="$ta" -v b="$EPOCHREALTIME" 'BEGIN { printf "%.2f", b - a }')
	[ -n "$dev" ] || { log "cycle $c: no new disk in $Q"; bad=$((bad + 1)); continue; }
	nap 1
	rings=$(ring_count "$dom" "$dev")
	qsum=$(qrun "$Q" "n=\$(nproc); for c in \$(seq 0 \$((n - 1))); do head -c 16M /dev/urandom > /tmp/p.\$c; taskset -c \$c dd if=/tmp/p.\$c of=/dev/$dev bs=1M seek=\$((c * 16)) oflag=direct conv=fsync status=none & done; wait; cat \$(for c in \$(seq 0 \$((n - 1))); do echo /tmp/p.\$c; done) | sha256sum | cut -d' ' -f1; rm -f /tmp/p.*")
	ncpu=$(qrun "$Q" nproc)
	rsum=$(qrun "$Q" "dd if=/dev/$dev bs=1M count=$((ncpu * 16)) iflag=direct status=none | sha256sum | cut -d' ' -f1")
	dsum=$(dd if="/dev/$loop" bs=1M count=$((ncpu * 16)) iflag=direct status=none | sha256sum | cut -d' ' -f1)
	if [ "$c" = "$CYCLES" ]; then
		log "last cycle: idle 70 s with the disk attached, then a 10 s ring sample"
		nap 70
		snap_rings "$OUT/idle.t0.rings"
		nap 10
		snap_rings "$OUT/idle.t1.rings"
		idle=$(awk -v d="$dom" -v v="$dev" 'FNR == NR { a[$2] = $6 + $7; next } $3 == d && $4 == v && ($2 in a) { s += $6 + $7 - a[$2] } END { print s + 0 }' "$OUT/idle.t0.rings" "$OUT/idle.t1.rings")
	fi
	td=$EPOCHREALTIME
	qvm-block detach "$Q" "dom0:$loop"
	t_det=$(awk -v a="$td" -v b="$EPOCHREALTIME" 'BEGIN { printf "%.2f", b - a }')
	nap 2
	left=$(ring_count "$dom" "$dev")
	benode=$(xenstore-ls -f "/local/domain/0/backend/vbd/$dom" 2> /dev/null | grep -c "params = \"/dev/$loop\"" || true)
	if [ "$qsum" = "$rsum" ] && [ "$qsum" = "$dsum" ] && [ "$left" = 0 ] && [ "$benode" = 0 ]; then good=$((good + 1)); else bad=$((bad + 1)); fi
	log "cycle $c: $dev attach ${t_att}s detach ${t_det}s rings=$rings data qube=${qsum:0:12} reread=${rsum:0:12} dom0=${dsum:0:12} rings_left=$left backend_nodes_left=$benode"
done
result "cycles=$CYCLES good=$good bad=$bad rings_per_attach=$rings idle_wakeups_10s_last_attach=${idle:-n/a}"
loop_remove "$loop"
loop=
[ "$bad" = 0 ]
