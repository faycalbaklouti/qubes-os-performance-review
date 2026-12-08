#!/bin/sh
# Private, non-persistent ftrace instance for counting Admin API calls (read-only observation).
set -e
T=/sys/kernel/tracing
I=$T/instances/pbdesk
grep -q pbdesk_sendto $T/kprobe_events || echo 'p:pbdesk_sendto __sys_sendto fd=$arg1 buf=+0($arg2):ustring len=$arg3 comm=$comm' >> $T/kprobe_events
[ -d $I ] || mkdir $I
echo 0 > $I/tracing_on
echo 1024 > $I/buffer_size_kb
echo 'buf ~ "admin.*"' > $I/events/kprobes/pbdesk_sendto/filter
echo 1 > $I/events/kprobes/pbdesk_sendto/enable
echo 1 > $I/events/sched/sched_process_exec/enable
echo > $I/trace
echo 1 > $I/tracing_on
echo "on: $(cat /proc/uptime)"
