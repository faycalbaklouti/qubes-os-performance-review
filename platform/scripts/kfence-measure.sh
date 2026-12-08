#!/bin/bash
# Root, inside the throwaway qube: count KFENCE sampling-timer work items and
# whole-qube wakeup indicators over SECONDS of idle time (ftrace on this qube
# only; tracing is switched off and the buffer cleared afterwards).
dur=${1:-30}
T=/sys/kernel/tracing
irqsum() { awk -v k="$1" '$1==k":"{s=0;for(i=2;i<=NF;i++) if($i~/^[0-9]+$/) s+=$i; print s}' /proc/interrupts; }
tmrsum() { awk '/xen-percpu/ && /virq/ && /timer[0-9]/ {for(i=2;i<=NF;i++) if($i~/^[0-9]+$/) s+=$i} END{print s+0}' /proc/interrupts; }
ctxt() { awk '/^ctxt/{print $2}' /proc/stat; }
echo "cmdline: $(tr ' ' '\n' < /proc/cmdline | grep -E 'kfence|swiotlb' | tr '\n' ' ')"
echo "kfence: deferrable=$(cat /sys/module/kfence/parameters/deferrable) sample_interval=$(cat /sys/module/kfence/parameters/sample_interval)"
echo 0 > $T/tracing_on; echo > $T/trace
echo 1 > $T/events/workqueue/workqueue_execute_start/enable
c0=$(irqsum CAL); t0=$(tmrsum); x0=$(ctxt)
echo 1 > $T/tracing_on; sleep "$dur"; echo 0 > $T/tracing_on
c1=$(irqsum CAL); t1=$(tmrsum); x1=$(ctxt)
echo 0 > $T/events/workqueue/workqueue_execute_start/enable
kf=$(grep -c 'function toggle_allocation_gate' $T/trace)
all=$(grep -c 'workqueue_execute_start' $T/trace)
echo > $T/trace
awk -v d="$dur" -v kf="$kf" -v all="$all" -v c="$((c1 - c0))" -v t="$((t1 - t0))" -v x="$((x1 - x0))" \
    'BEGIN{printf "over %ds: toggle_allocation_gate/s=%.2f all-work-items/s=%.2f timer-irq/s=%.1f CAL/s=%.1f ctxt/s=%.1f\n", d, kf/d, all/d, t/d, c/d, x/d}'
