#!/bin/sh
T=/sys/kernel/tracing
I=$T/instances/pbdesk
[ -d $I ] && { echo 0 > $I/tracing_on; echo 0 > $I/events/kprobes/pbdesk_sendto/enable 2>/dev/null; echo 0 > $I/events/sched/sched_process_exec/enable; rmdir $I; }
grep -q pbdesk_sendto $T/kprobe_events && echo '-:pbdesk_sendto' >> $T/kprobe_events
echo "off; kprobe_events now:"; cat $T/kprobe_events; ls $T/instances
