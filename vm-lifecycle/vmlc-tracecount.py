#!/usr/bin/python3
"""Run inside a qube booted with trace_event=sched:sched_process_exec,...
Counts execs (by filename) during boot, split at the time the qrexec agent
was exec'ed and at the time the user's qrexec-fork-server was exec'ed."""
import collections
import re

execs = []
forks = 0
pat = re.compile(r"\s(\d+\.\d+): sched_process_exec: filename=(\S+) pid=(\d+)")
for line in open("/sys/kernel/tracing/trace", errors="replace"):
    if "sched_process_fork" in line:
        forks += 1
    m = pat.search(line)
    if m:
        execs.append((float(m.group(1)), m.group(2)))
t_agent = next((t for t, f in execs if f.endswith("/qrexec-agent")), None)
t_fork = next((t for t, f in execs if f.endswith("/qrexec-fork-server")), None)
print("total execs in trace buffer: %d, forks: %d" % (len(execs), forks))
print("qrexec-agent exec at %s s, qrexec-fork-server exec at %s s" % (t_agent, t_fork))
for label, limit in (("before qrexec-agent exec", t_agent), ("before qrexec-fork-server exec", t_fork), ("all", None)):
    sel = [f for t, f in execs if limit is None or t <= limit]
    c = collections.Counter(f.rsplit("/", 1)[-1] for f in sel)
    print("== %s: %d execs; top:" % (label, len(sel)))
    for name, n in c.most_common(25):
        print("   %4d %s" % (n, name))
