#!/usr/bin/env python3
"""perf2bm scenario 3b: timeline of one repeat around the raise, adapted from kit2/s3trace.py. The grower's
hotplug-max, meminfo and target writes (recorder), the daemon's handled reports (balance_when_ lines) and applied
balances with the grower's act / pref / last_target and request (journal), and the grower's Xen allocation every
0.2 s with its last report, from 1 s before the raise to SPAN s after it.
Usage: s3btrace.py RUNSDIR RUN REPEAT [SPAN]
"""
import bisect
import re
import sys
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+)")
STAT_DOM = re.compile(r"^stat: dom '(\d+)' act=(\d+) pref=(\d+) last_target=(\d+)")
REQ = re.compile(r"\('(\d+)', (\d+)\)")


def main():
    runs, run, i = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    span = float(sys.argv[4]) if len(sys.argv) > 4 else 6.0
    d = runs / run
    mk = {m[1]: float(m[2]) for m in map(MRE.match, (d / "scen.log").read_text().splitlines()) if m}
    names = {p[1]: p[0] for p in (line.split() for line in (d / "pre-xl-list.txt").read_text().splitlines()[1:]) if len(p) > 1}
    g = next(k for k, v in names.items() if v == "perf2bm-qm-g")
    r = mk["raise_%d" % i]
    a, b = r - 1.0, r + span
    ev, alloc, demand = [], [], []
    for name in ("grow_begin_%d" % i, "go_%d" % i, "started_%d" % i):
        if name in mk and a <= mk[name] < b:
            ev.append((mk[name], "mark   %s" % name))
    for line in (d / "rec.txt").read_text().splitlines():
        p = line.split()
        if not p or p[0] not in ("S", "E"):
            continue
        t = float(p[1])
        if not a <= t < b:
            continue
        if p[0] == "S":
            alloc.append((t, int(dict(x.split("=") for x in p[2:]).get(g, 0))))
        elif len(p) > 3 and p[3].isdigit() and p[2].startswith("/local/domain/%s/memory/" % g):
            k = p[2].rsplit("/", 1)[1]
            if k == "meminfo":
                demand.append((t, int(p[3]) >> 10))
            if k in ("meminfo", "target", "hotplug-max"):
                ev.append((t, "xs     %-11s %5d MiB" % (k, int(p[3]) >> 10)))
    gstat = None
    for line in (d / "journal-unit.txt").read_text(errors="replace").splitlines():
        m = JRE.match(line)
        if not m or not a <= float(m[1]) < b:
            continue
        t, msg = float(m[1]), m[5]
        s = STAT_DOM.match(msg)
        if s and s[1] == g:
            gstat = "grower act %d pref %d last_target %d MiB" % (int(s[2]) >> 20, int(s[3]) >> 20, int(s[4]) >> 20)
        elif msg.startswith("stat: xenfree="):
            req = dict(REQ.findall(msg))
            ev.append((t, "daemon applied balance: %s; grower request %s MiB" % (
                gstat, int(req[g]) >> 20 if g in req else "-")))
            gstat = None
        elif msg.startswith("balance_when_"):
            ev.append((t, "daemon %s" % msg.split("(")[0]))
        elif msg.startswith("mem-set domain %s " % g):
            ev.append((t, "daemon mem-set grower %d MiB" % (int(msg.split()[-1]) >> 20)))
    print("== %s repeat %d (grower domid %s): times relative to the raise (hotplug-max write)" % (run, i, g))
    for t, s in sorted(ev):
        print("  %+7.3f %s" % (t - r, s))
    ks = [t for t, _ in demand]
    print("  grower allocation every 0.2 s (MiB) and its last report:")
    for t, v in alloc[::2]:
        j = bisect.bisect_right(ks, t) - 1
        print("    %+6.2f alloc %5d  reported %s" % (t - r, v >> 10, demand[j][1] if j >= 0 else "-"))


main()
