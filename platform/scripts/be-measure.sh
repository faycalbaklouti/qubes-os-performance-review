#!/bin/bash
# Backend-side (throwaway driver-domain qube) measurement, read-only:
# per-5 s wakeups of the blkback ring threads plus interrupt deltas.
# usage: be-measure.sh SECONDS LABEL
dur=${1:-60}; label=${2:-run}
irq() { awk -v k="$1" '$1==k":" {s=0; for(i=2;i<=NF;i++) if ($i ~ /^[0-9]+$/) s+=$i; print s}' /proc/interrupts; }
timers() { awk '/xen-percpu/ && /virq/ && /timer[0-9]/ {for(i=2;i<=NF;i++) if ($i ~ /^[0-9]+$/) s+=$i} END {print s+0}' /proc/interrupts; }
echo "=== $label $(date -u +%FT%TZ) taint=$(cat /proc/sys/kernel/tainted)"
c0=$(irq CAL); t0=$(timers); s0=$(awk '/^ctxt/ {print $2}' /proc/stat)
python3 /root/pb/thr-series.py '^[0-9]+\.xvd' "$dur" 5
c1=$(irq CAL); t1=$(timers); s1=$(awk '/^ctxt/ {print $2}' /proc/stat)
echo "# whole-qube over ${dur}s: CAL/s=$(( (c1-c0)/dur )) timer-virq/s=$(( (t1-t0)/dur )) ctxt/s=$(( (s1-s0)/dur ))"
