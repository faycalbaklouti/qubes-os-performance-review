#!/bin/bash
# Backend-side observer (throwaway backend qube). usage: watch.sh LABEL DUR [PGSTAT_AT]
# ftrace on the blkback entry points + per-second ring-thread wake-ups for DUR s.
. /root/pb/tr.sh
label=$1; dur=$2; pgat=${3:-0}
P=/sys/module/xen_blkback/parameters
tr_start xen_blkbk_unmap_purged_grants xen_blkif_be_int xen_blkif_ring_kick xen_blkif_kick_all reclaim_memory 2>&1 | grep -v 'cannot trace'
m0=$(dmesg | grep -c 'pg:')
if [ "$pgat" != 0 ]; then
    ( sleep "$pgat"; echo "pgstat-on $(cut -d' ' -f1 /proc/uptime)" > /root/pb/pg.txt; echo 1 > $P/log_stats; sleep 0.4; echo 0 > $P/log_stats ) &
fi
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' "$dur" 1 > /root/pb/w.txt
wait
tr_stop
tr=$T/trace
nint=$(grep -c ' xen_blkif_be_int' $tr)
first=$(grep ' xen_blkif_be_int' $tr | head -1 | awk '{print $4}' | tr -d :)
last=$(grep ' xen_blkif_be_int' $tr | tail -1 | awk '{print $4}' | tr -d :)
echo "[$label] frontend events seen by the backend: $nint (first $first, last $last)"
grep ' xen_blkbk_unmap_purged_grants' $tr | awk -v l="${last:-0}" -v f="${first:-0}" -v lab="$label" \
    '{t=$4; sub(":","",t); printf "[%s] unmap work at %s = first event + %.3f s = last event + %.3f s (%s)\n", lab, t, t-f, t-l, $1}' | head -60
echo "[$label] unmap work runs: $(grep -c ' xen_blkbk_unmap_purged_grants' $tr)  ring kicks: $(grep -c ' xen_blkif_ring_kick' $tr)  kick_all: $(grep -c ' xen_blkif_kick_all' $tr)  reclaim_memory: $(grep -c ' reclaim_memory' $tr)"
echo "[$label] ring-thread wake-ups per second, summed over rings: $(awk '/^t=/ {s=0; for(i=3;i<=NF;i++) s+=$i; printf "%d ", s}' /root/pb/w.txt)"
echo "[$label] total ring-thread wake-ups in ${dur}s: $(awk '/^t=/ {for(i=3;i<=NF;i++) s+=$i} END {print s+0}' /root/pb/w.txt)"
if [ "$pgat" != 0 ]; then
    echo "[$label] persistent grants still mapped at +${pgat}s ($(cat /root/pb/pg.txt)):"
    dmesg | grep 'pg:' | tail -n +$((m0+1)) | sed 's/^/    /' | tail -4
fi
tr_off
