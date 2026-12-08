#!/usr/bin/env python3
# Count balloon target changes seen by this qube and the CPU of the xen-balloon kthread (read-only).
import os, time, sys
T = '/sys/devices/system/xen_memory/xen_memory0/target_kb'
dur = float(sys.argv[1]) if len(sys.argv) > 1 else 60
def kthread_cpu(name='xen-balloon'):
    for p in os.listdir('/proc'):
        if p.isdigit():
            try:
                with open(f'/proc/{p}/stat') as f:
                    s = f.read()
                if s[s.index('(')+1:s.rindex(')')] == name:
                    fl = s[s.rindex(')')+2:].split()
                    return (int(fl[11]) + int(fl[12])) / os.sysconf('SC_CLK_TCK')
            except OSError:
                pass
    return 0.0
c0 = kthread_cpu(); t0 = time.time()
prev = int(open(T).read()); changes = 0; moved = 0; first = prev
while time.time() - t0 < dur:
    time.sleep(0.05)
    v = int(open(T).read())
    if v != prev:
        changes += 1; moved += abs(v - prev); prev = v
dt = time.time() - t0; c1 = kthread_cpu()
print(f'{dt:.0f}s: {changes} target changes ({changes/dt:.2f}/s), moved {moved/1024:.0f} MiB total, net {(prev-first)/1024:+.0f} MiB, xen-balloon kthread {100*(c1-c0)/dt:.2f}% of a CPU')
