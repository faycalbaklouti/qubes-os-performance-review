#!/usr/bin/python3
# qmemman-fix live monitor (dom0, read-only): counts xenstore writes of memory/target, memory/static-max
# and memory/meminfo of every domain for DUR seconds (xenstore watch on /local/domain).
import json
import sys
import threading
import time

import xen.lowlevel.xs

dur, out = float(sys.argv[1]), sys.argv[2]
xs = xen.lowlevel.xs.xs()
xs.watch("/local/domain", "qmm-mon")
events = []
names = {}
lock = threading.Lock()


def name(d):
    if d not in names:
        n = xs.read("", "/local/domain/%s/name" % d)
        names[d] = n.decode() if n else "?"
    return names[d]


def loop():
    while True:
        path, _tok = xs.read_watch()
        p = path.split("/")
        if len(p) != 6 or p[4] != "memory" or p[5] not in ("target", "static-max", "meminfo"):
            continue
        v = xs.read("", path)
        with lock:
            events.append((time.time(), p[3], p[5], int(v) if v and v.isdigit() else None))


AVAIL = "/var/run/qubes/qmemman-avail-mem"
avail = []


def avail_loop():
    import os
    prev = None
    while True:
        try:
            st = os.stat(AVAIL).st_mtime_ns
            if st != prev:
                prev = st
                with open(AVAIL) as f:
                    avail.append((time.time(), int(f.read())))
        except (OSError, ValueError):
            pass
        time.sleep(0.25)


t0 = time.time()
threading.Thread(target=loop, daemon=True).start()
threading.Thread(target=avail_loop, daemon=True).start()
time.sleep(dur)
with lock:
    ev = [e for e in events if e[0] >= t0]
per = {}
last = {}
for t, d, k, v in ev:
    s = per.setdefault(d, dict(name=name(d), target_writes=0, target_changes=0, target_gross_mib=0.0,
                               staticmax_writes=0, meminfo_writes=0))
    if k == "target":
        s["target_writes"] += 1
        if d in last and v is not None and last[d] is not None:
            if v != last[d]:
                s["target_changes"] += 1
                s["target_gross_mib"] += abs(v - last[d]) / 1024.0
        last[d] = v
    elif k == "static-max":
        s["staticmax_writes"] += 1
    else:
        s["meminfo_writes"] += 1
av = [a for a in avail if a[0] >= t0 + 0.3]
json.dump(dict(t0=t0, dur=dur, per_domain=per, events=ev, avail=avail), open(out, "w"), indent=0)
tot = lambda k: sum(s[k] for s in per.values())
print("window %.0f s: memory/target writes %d (changed %d, gross %.0f MiB), static-max writes %d, meminfo writes %d" % (
    dur, tot("target_writes"), tot("target_changes"), tot("target_gross_mib"), tot("staticmax_writes"),
    tot("meminfo_writes")))
print("qmemman-avail-mem rewritten (mtime changed, 4 Hz poll) %d times in the window" % len(av))
for d, s in sorted(per.items(), key=lambda x: int(x[0])):
    print("  %5s %-16s target writes %4d (changed %3d, gross %7.0f MiB) static-max %4d meminfo %4d" % (
        d, s["name"], s["target_writes"], s["target_changes"], s["target_gross_mib"], s["staticmax_writes"],
        s["meminfo_writes"]))
