#!/usr/bin/python3
# qube side, read-only /proc: Xorg CPU, context switches and gntalloc churn over N seconds.
# gntalloc gives each allocation a file offset from a counter that only grows, so the
# growth of the highest offset mapped by Xorg is the amount of memory it allocated.
import os
import sys
import time

dur = float(sys.argv[1])
pid = int(os.popen("pgrep -x Xorg").read().split()[0])
tck = os.sysconf("SC_CLK_TCK")


def stat():
    f = open("/proc/%d/stat" % pid).read().rsplit(")", 1)[1].split()
    cs = 0
    for line in open("/proc/%d/status" % pid):
        if "ctxt_switches" in line:
            cs += int(line.split(":")[1])
    return int(f[11]), int(f[12]), cs


def gnt():
    top, n = 0, 0
    for line in open("/proc/%d/maps" % pid):
        if line.rstrip().endswith("/dev/xen/gntalloc"):
            p = line.split()
            a, b = (int(x, 16) for x in p[0].split("-"))
            top = max(top, int(p[2], 16) + b - a)
            n += 1
    return top, n


u0, s0, c0 = stat()
g0, n0 = gnt()
t0 = time.time()
gmax = g0
while time.time() - t0 < dur:
    time.sleep(0.02)
    gmax = max(gmax, gnt()[0])
u1, s1, c1 = stat()
g1, n1 = gnt()
dt = time.time() - t0
gmax = max(gmax, g1)
print("Xorg usr %.2f%% sys %.2f%% ctxsw %.1f/s gntalloc %.2f MB/s mappings %d -> %d (%.0f s)" % (
    100.0 * (u1 - u0) / tck / dt, 100.0 * (s1 - s0) / tck / dt, (c1 - c0) / dt,
    (gmax - g0) / dt / 1e6, n0, n1, dt))
