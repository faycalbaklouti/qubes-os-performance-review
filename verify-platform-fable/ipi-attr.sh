#!/bin/bash
# dom0, read-only, 5 s: attribute "call function single" wake-up IPIs to the task being woken.
# Uses a private ftrace instance so that no other tracing session is disturbed.
I=/sys/kernel/tracing/instances/pbverifypf
mkdir "$I" || exit 1
trap 'echo 0 > $I/tracing_on; rmdir $I' EXIT
echo 4096 > $I/buffer_size_kb
echo 1 > $I/events/sched/sched_waking/enable
echo 1 > $I/events/ipi/ipi_send_cpu/enable || echo "no ipi_send_cpu event"
c0=$(awk '$1=="CAL:" {s=0; for(i=2;i<=NF;i++) if ($i ~ /^[0-9]+$/) s+=$i; print s}' /proc/interrupts)
echo 1 > $I/tracing_on; sleep 5; echo 0 > $I/tracing_on
c1=$(awk '$1=="CAL:" {s=0; for(i=2;i<=NF;i++) if ($i ~ /^[0-9]+$/) s+=$i; print s}' /proc/interrupts)
echo "CAL interrupts received in 5 s: $((c1-c0)); rings: $(ps -eo comm | grep -cE '^[0-9]+\.xvd'); lost events: $(cat $I/per_cpu/cpu*/stats | awk '/overrun|dropped/ {s+=$2} END {print s}')"
awk '
/sched_waking:/ { match($0, /\[[0-9]+\]/); cpu=substr($0, RSTART, RLENGTH); c=$0; sub(/.*comm=/, "", c); sub(/ pid=.*/, "", c); last[cpu]=c; nw++; if (c ~ /^[0-9]+\.xvd/) nwr++; next }
/ipi_send_cpu:/ { match($0, /\[[0-9]+\]/); cpu=substr($0, RSTART, RLENGTH); ni++; if ($0 !~ /ttwu_queue_wakelist/) { other++; next }
    c=last[cpu]; if (c ~ /^[0-9]+\.xvd/) k="blkback ring thread"; else { k=c; sub(/[\/:0-9-]+$/, "", k) } t[k]++ }
END { printf "sched_waking events: %d (ring threads: %d); ipi_send_cpu events: %d (not wake-ups: %d)\n", nw, nwr, ni, other;
      for (k in t) printf "%6d  %s\n", t[k], k | "sort -rn | head -12" }' $I/trace
