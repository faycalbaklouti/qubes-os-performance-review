#!/usr/bin/env bash
# (c) Parameter writes and online resize while the rings are idle.
# Usage: t-c-resize-param.sh --label L [--qube bbtest-01] [--pgrant 20] [--grow-mib 1024]
# 1. Grants mapped, rings asleep: lower persistent_grant_unused_seconds and time
#    the unmap work against the test qube's last I/O (ftrace, boot clock). Rings
#    of other qubes whose grants are already older than --pgrant unmap at the
#    write; the test qube's grants are expected about --pgrant s after its I/O.
# 2. Rewrite max_buffer_pages with its own value: every ring must be kicked once.
# 3. qvm-volume resize of the running qube's private volume: time until blkback
#    publishes the new size in xenstore, frontend size, filesystem growth.
set -euo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

Q=$PREFIX-01 PGRANT=20 GROW=1024 LABEL=
while [ $# -gt 0 ]; do
	case $1 in
	--label) LABEL=$2 ;;
	--qube) Q=$2 ;;
	--pgrant) PGRANT=$2 ;;
	--grow-mib) GROW=$2 ;;
	*) die "unknown option $1" ;;
	esac
	shift 2
done
begin_test resize-param
orig_pg=$(param_get persistent_grant_unused_seconds)
test_cleanup() {
	[ "$(param_get persistent_grant_unused_seconds)" = "$orig_pg" ] || param_set persistent_grant_unused_seconds "$orig_pg"
	trace_restore
}
create_kit_qube "$Q" 4
start_and_wait "$Q"
dom=$(domid_of "$Q")
log "$Q is domid $dom; its xvdb rings: $(ring_count "$dom" xvdb)"

log "part 1: grants mapped and rings idle, then persistent_grant_unused_seconds $orig_pg -> $PGRANT"
traced=yes
trace_begin xen_blkbk_unmap_purged_grants xen_blkif_kick_all || traced=no
qrun "$Q" 'for c in $(seq 0 $(($(nproc) - 1))); do taskset -c $c dd if=/dev/xvdb of=/dev/null bs=1M count=8 skip=$((c * 16)) iflag=direct status=none; done; echo burst-done'
t_io=$(uptime_s)
nap 3
snap_rings "$OUT/p.t0.rings"
nap 3
snap_rings "$OUT/p.t1.rings"
read -r _ idle_rate <<< "$(ring_rate "$OUT/p.t0.rings" "$OUT/p.t1.rings")"
t_w=$(uptime_s)
param_set persistent_grant_unused_seconds "$PGRANT"
nap $((PGRANT + 8))
param_set persistent_grant_unused_seconds "$orig_pg"
if [ "$traced" = yes ]; then
	trace_end "$OUT/p.trace"
	rel=$(trace_times "$OUT/p.trace" xen_blkbk_unmap_purged_grants | awk -v t="$t_io" '{ printf "%.3f\n", $1 - t }')
	unmaps=$(echo "$rel" | grep . | paste -sd, - || true)
	at_write=$(echo "$rel" | awk -v w="$(awk -v a="$t_w" -v b="$t_io" 'BEGIN { print a - b }')" 'NF && $1 >= w - 0.2 && $1 <= w + 1 { n++ } END { print n + 0 }')
	near=$(echo "$rel" | awk -v p="$PGRANT" 'NF && $1 >= p - 0.5 && $1 <= p + 1 { n++ } END { print n + 0 }')
	kicks=$(trace_count "$OUT/p.trace" xen_blkif_kick_all)
else
	unmaps=untraced at_write=untraced near=untraced kicks=untraced
fi
result "part=pgrant pgrant=$PGRANT write_s_after_io=$(awk -v a="$t_w" -v b="$t_io" 'BEGIN { printf "%.2f", a - b }') all_ring_wakeups_per_s_before_write=$idle_rate kick_all_calls=$kicks unmaps_at_write=$at_write unmaps_near_io_plus_pgrant=$near unmap_times_s_after_io=${unmaps:-none}"

log "part 2: rewrite max_buffer_pages with its own value while idle"
nap 70
traced=yes
trace_begin xen_blkif_ring_kick || traced=no
snap_rings "$OUT/k.t0.rings"
param_set max_buffer_pages "$(param_get max_buffer_pages)"
nap 2
snap_rings "$OUT/k.t1.rings"
[ "$traced" = yes ] && { trace_end "$OUT/k.trace"; rk=$(trace_count "$OUT/k.trace" xen_blkif_ring_kick); } || rk=untraced
woken=$(awk 'FNR == NR { a[$2] = $6 + $7; next } ($2 in a) { n++; if ($6 + $7 > a[$2]) w++ } END { printf "%d/%d", w, n }' "$OUT/k.t0.rings" "$OUT/k.t1.rings")
result "part=param-kick rings=$(ring_count) ring_kicks=$rk rings_woken_within_2s=$woken"

log "part 3: online resize of $Q:private while its rings are idle"
nap 70
be=/local/domain/0/backend/vbd/$dom/51728
sec0=$(xenstore-read "$be/sectors")
fsz0=$(qrun "$Q" 'cat /sys/block/xvdb/size')
df0=$(qrun "$Q" 'df -B1M --output=size /rw | tail -1' | tr -d ' ')
vol0=$(qvm-volume info "$Q:private" size)
traced=yes
trace_begin xen_blkif_ring_kick || traced=no
snap_rings "$OUT/r.t0.rings"
t_up=$(uptime_s)
t0=$EPOCHREALTIME
qvm-volume resize "$Q:private" $((vol0 + GROW * 1048576)) > "$OUT/resize-cmd.txt" 2>&1 &
rp=$!
t_be=none
for _ in $(seq 1 3000); do
	if [ "$(xenstore-read "$be/sectors")" != "$sec0" ]; then t_be=$(awk -v a="$t0" -v b="$EPOCHREALTIME" 'BEGIN { printf "%.3f", b - a }'); break; fi
	sleep 0.02
done
rrc=0
wait "$rp" || rrc=$?
t_cmd=$(awk -v a="$t0" -v b="$EPOCHREALTIME" 'BEGIN { printf "%.3f", b - a }')
nap 3
snap_rings "$OUT/r.t1.rings"
[ "$traced" = yes ] && { trace_end "$OUT/r.trace"; rk=$(trace_count "$OUT/r.trace" xen_blkif_ring_kick); } || rk=untraced
fsz1=$(qrun "$Q" 'cat /sys/block/xvdb/size')
df1=$(qrun "$Q" 'df -B1M --output=size /rw | tail -1' | tr -d ' ')
vbd_lines=$(dmesg_since "$t_up" | grep -c 'VBD Resize: new size' || true)
result "part=resize grow_mib=$GROW qvm_volume_rc=$rrc backend_new_size_after_s=$t_be command_s=$t_cmd sectors=$sec0->$(xenstore-read "$be/sectors") frontend_sectors=$fsz0->$fsz1 rw_fs_mib=$df0->$df1 vbd_resize_log_lines=$vbd_lines ring_kicks=$rk"
[ "$rrc" = 0 ] && [ "$fsz1" -gt "$fsz0" ]
