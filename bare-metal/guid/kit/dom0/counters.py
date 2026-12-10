#!/usr/bin/python3
"""usage: counters.py PID IRQ[,IRQ...] [LABEL]

Prints one JSON object with the counters of one measurement point: the interrupt counts of the given
event-channel IRQs (summed over all CPUs, from /proc/interrupts) and the counters of the qubes-guid process PID
(voluntary and involuntary context switches of all threads and of the main thread, scheduler run count and
run/wait time from /proc/PID/schedstat, read/write system calls from /proc/PID/io, user/system CPU ticks from
/proc/PID/stat, thread count). The environment variable PROC points at another /proc tree (dry run).
"""
import json
import os
import sys
import time

PROC = os.environ.get('PROC', '/proc')


def irq_counts(irqs):
    counts = {}
    with open(PROC + '/interrupts') as f:
        ncpu = len(f.readline().split())
        for line in f:
            parts = line.split()
            if parts and parts[0].rstrip(':') in irqs:
                counts[parts[0].rstrip(':')] = sum(int(x) for x in parts[1:1 + ncpu])
    return counts


def proc_counters(pid):
    base = '%s/%s' % (PROC, pid)
    c = {}
    with open(base + '/stat') as f:
        stat = f.read().rsplit(')', 1)[1].split()
    c['utime'], c['stime'], c['threads'] = int(stat[11]), int(stat[12]), int(stat[17])
    c['vcs'] = c['nvcs'] = 0
    for tid in os.listdir(base + '/task'):
        with open('%s/task/%s/status' % (base, tid)) as f:
            for line in f:
                key, _, value = line.partition(':')
                if key in ('voluntary_ctxt_switches', 'nonvoluntary_ctxt_switches'):
                    short = 'vcs' if key.startswith('vol') else 'nvcs'
                    c[short] += int(value)
                    if tid == str(pid):
                        c['main_' + short] = int(value)
    with open(base + '/schedstat') as f:
        run_ns, wait_ns, slices = f.read().split()
    c['run_ns'], c['wait_ns'], c['slices'] = int(run_ns), int(wait_ns), int(slices)
    with open(base + '/io') as f:
        io = dict(line.split(': ') for line in f.read().splitlines())
    c['syscr'], c['syscw'] = int(io['syscr']), int(io['syscw'])
    return c


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    pid = sys.argv[1]
    irqs = [i for i in sys.argv[2].split(',') if i]
    snap = {'label': sys.argv[3] if len(sys.argv) > 3 else '', 't': time.monotonic(), 'wall': time.time(),
            'pid': int(pid), 'irqs': irqs, 'tck': os.sysconf('SC_CLK_TCK')}
    snap['irq'] = irq_counts(set(irqs))
    snap['irq_sum'] = sum(snap['irq'].values())
    try:
        snap['proc'] = proc_counters(pid)
        snap['alive'] = True
    except (OSError, ValueError, IndexError, KeyError) as e:
        snap['proc'] = None
        snap['alive'] = False
        snap['error'] = '%s: %s' % (type(e).__name__, e)
    print(json.dumps(snap, sort_keys=True))


if __name__ == '__main__':
    main()
