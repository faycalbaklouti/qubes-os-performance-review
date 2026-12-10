#!/usr/bin/env python3
"""perf2bm scenario 3: timeline of one growth repeat. The grower's reported use (meminfo) and target writes, the
daemon's handled events and applied balances (journal), the grower's Xen allocation every 0.5 s (recorder), and its
guest sampler lines (MemFree, SwapFree, pswpin, pswpout, balloon ticks) once a second.
Usage: s3trace.py RUNSDIR GUESTDIR RUN REPEAT
"""
import bisect
import re
import sys
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+)")


def main():
    runs, gdir, run, i = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], int(sys.argv[4])
    d = runs / run
    mk = {m[1]: (float(m[2]), float(m[3])) for m in map(MRE.match, (d / "scen.log").read_text().splitlines()) if m}
    names = {p[1]: p[0] for p in (line.split() for line in (d / "pre-xl-list.txt").read_text().splitlines()[1:]) if len(p) > 1}
    g = next(k for k, v in names.items() if v == "perf2bm-qm-g")
    (a, aw), b = mk["grow_begin_%d" % i], mk["grow_end_%d" % i][0] + 10
    ev, alloc, demand = [], [], []
    for line in (d / "rec.txt").read_text().splitlines():
        p = line.split()
        if not p or p[0] not in ("S", "E"):
            continue
        t = float(p[1])
        if p[0] == "S" and a <= t < b:
            alloc.append((t, dict(x.split("=") for x in p[2:]).get(g)))
        elif p[0] == "E" and len(p) > 3 and p[3].isdigit() and a <= t < b:
            if p[2] == "/local/domain/%s/memory/meminfo" % g:
                ev.append((t, "report %5d MiB" % (int(p[3]) >> 10)))
                demand.append((t, int(p[3]) >> 10))
            elif p[2] == "/local/domain/%s/memory/target" % g:
                ev.append((t, "target %5d MiB" % (int(p[3]) >> 10)))
    for line in (d / "journal-unit.txt").read_text(errors="replace").splitlines():
        m = JRE.match(line)
        if m and a <= float(m[1]) < b and (m[5].startswith("balance_when_") or m[5].startswith("stat: xenfree=")
                                           or "too small" in m[5] or "Traceback" in m[5]):
            ev.append((float(m[1]), "daemon " + m[5][:70]))
    print("== %s repeat %d (grower domid %s), window %.1f s" % (run, i, g, b - a))
    for t, s in sorted(ev):
        print("  +%6.2f %s" % (t - a, s))
    ks = [t for t, _ in demand]
    print("  grower allocation every 0.5 s (MiB) and its last report:")
    for t, v in alloc[::5]:
        j = bisect.bisect_right(ks, t) - 1
        print("    +%5.1f alloc %5d  reported %s" % (t - a, int(v or 0) >> 10, demand[j][1] if j >= 0 else "-"))
    off = next(float(p[1]) for p in (line.split() for line in (gdir / "offsets.txt").read_text().splitlines()) if p[0] == "perf2bm-qm-g")
    print("  guest sampler (s after start: MemFree SwapFree MiB, pswpin pswpout, balloon ticks):")
    for line in (gdir / "perf2bm-qm-g.log").read_text().splitlines():
        p = line.split()
        if len(p) >= 11 and not p[0].startswith("#") and aw - 1 <= float(p[0]) - off < aw + (b - a):
            print("    +%5.1f %6d %6d  %8s %8s  %s" % (float(p[0]) - off - aw, int(p[3]) >> 10, int(p[6]) >> 10, p[7], p[8], p[10]))


main()
