#!/usr/bin/env python3
"""perf2bm scenario 3: for one growth repeat, the longest pauses between events the daemon handled during the
repeat, every domain's act/pref at the daemon's last balance before its first low-memory line, and each qube's
used swap at that moment (guest sampler). Usage: s3detail.py RUNSDIR GUESTDIR RUN:REPEAT...
"""
import re
import sys
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+)")
SRE = re.compile(r"^stat: dom '(\d+)' act=(\d+) pref=(\d+) last_target=(\d+)")


def used_swap(gdir, wall):
    offs = dict((p[0], float(p[1])) for p in (line.split() for line in (gdir / "offsets.txt").read_text().splitlines()) if len(p) >= 2)
    out = {}
    for q, off in offs.items():
        best = None
        for line in (gdir / (q + ".log")).read_text().splitlines():
            p = line.split()
            if len(p) >= 11 and not p[0].startswith("#"):
                if float(p[0]) - off > wall:
                    break
                best = p
        if best:
            out[q.replace("perf2bm-qm-", "")] = (int(best[5]) - int(best[6])) >> 10
    return out


def detail(runs, gdir, run, i):
    d = runs / run
    mk = {m[1]: (float(m[2]), float(m[3])) for m in map(MRE.match, (d / "scen.log").read_text().splitlines()) if m}
    names = {p[1]: p[0].replace("perf2bm-qm-", "") for p in (line.split() for line in (d / "pre-xl-list.txt").read_text().splitlines()[1:]) if len(p) > 1}
    (a, aw), b = mk["grow_begin_%d" % i], mk["grow_end_%d" % i][0]
    journal = [(float(m[1]), m[5]) for m in map(JRE.match, (d / "journal-unit.txt").read_text(errors="replace").splitlines()) if m]
    handled = [t for t, m in journal if a <= t < b and m.startswith("balance_when_")]
    gaps = sorted(((y - x, x - a) for x, y in zip(handled, handled[1:])), reverse=True)[:3]
    print("== %s repeat %d: %d handled events; longest pauses (s, at s after start): %s" % (
        run, i, len(handled), ", ".join("%.2f at +%.2f" % g for g in gaps)))
    low = [t for t, m in journal if a <= t < b and m.startswith("balance_when_low_on_mem")]
    if not low:
        print("   no low-memory line")
        return
    last = max(t for t, m in journal if a <= t < low[0] and m.startswith("stat: dom '"))
    rows = {}
    for t, m in journal:
        s = SRE.match(m) if last - 0.02 <= t <= last else None
        if s:
            rows[names.get(s[1], s[1])] = (int(s[2]) >> 20, int(s[3]) >> 20)
    swap = used_swap(gdir, aw + (low[0] - a)) if gdir.exists() else {}
    print("   first low-memory line at +%.2f s; last balance before it at +%.2f s" % (low[0] - a, last - a))
    print("   domain: act / pref MiB (used swap MiB): " + "; ".join(
        "%s %d / %d%s" % (k, v[0], v[1], " (%d)" % swap[k] if k in swap else "") for k, v in sorted(rows.items())))
    print("   all domains but the grower: act %d, pref %d MiB" % (
        sum(v[0] for k, v in rows.items() if k != "g"), sum(v[1] for k, v in rows.items() if k != "g")))


def main():
    runs, gdir = Path(sys.argv[1]), Path(sys.argv[2])
    for spec in sys.argv[3:]:
        run, i = spec.split(":")
        detail(runs, gdir, run, int(i))


main()
