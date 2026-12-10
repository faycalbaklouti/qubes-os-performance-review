#!/usr/bin/env python3
"""perf2bm scenario 3, two checks over all repeats of the given runs:
1. pauses of 0.4 s or more between events the daemon handled while the grower grew (from the start to the end of its
   allocation plus 0.2 s): whether the balance before the pause was applied, how many qubes its request shrank,
   how much memory it moved, when the grower's own mem-set came, and how many reports the grower sent meanwhile;
2. the daemon's first low-memory decision in each repeat: applied or dropped, and how many qubes the balance before
   it left 10 MiB or more above their preferred memory (the donor line in balance_when_low_on_mem()).
Usage: s3cases.py RUNSDIR RUN...
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
SRE = re.compile(r"^stat: dom '(\d+)' act=(\d+) pref=(\d+) last_target=(\d+)")
SETRE = re.compile(r"^mem-set domain (\d+) to (\d+)$")
DONOR_LINE = 10 * 1024 * 1024


def load(d):
    marks = {l.split()[1]: float(l.split()[2].split("=")[1]) for l in (d / "scen.log").read_text().splitlines() if l.startswith("MARK ")}
    journal = [(float(m[1]), m[5]) for m in map(JRE.match, (d / "journal-unit.txt").read_text(errors="replace").splitlines()) if m]
    names = {p[1]: p[0] for p in (l.split() for l in (d / "pre-xl-list.txt").read_text().splitlines()[1:]) if len(p) > 1}
    grower = next(k for k, v in names.items() if v == "perf2bm-qm-g")
    reports = [float(p[1]) for p in (l.split() for l in (d / "rec.txt").read_text().splitlines())
               if len(p) > 3 and p[0] == "E" and p[2] == "/local/domain/%s/memory/meminfo" % grower]
    return marks, journal, reports, grower


def balance_at(journal, t0):
    act, pref, reqs = {}, {}, {}
    for t, m in journal:
        if t0 - 0.02 <= t <= t0 + 0.05:
            s = SRE.match(m)
            if s:
                act[s[1]], pref[s[1]] = int(s[2]), int(s[3])
            if m.startswith("stat: xenfree="):
                reqs = {k: int(v) for k, v in re.findall(r"\('(\d+)', (\d+)\)", m)}
    return act, pref, reqs


def main():
    runs = Path(sys.argv[1])
    decisions = Counter()
    print("== pauses of 0.4 s or more while the grower grew")
    lines = []
    for name in sys.argv[2:]:
        d = runs / name
        marks, journal, reports, grower = load(d)
        for r in json.loads((d / "s3-summary.json").read_text())["repeats"]:
            a, b = marks["grow_begin_%d" % r["i"]], marks["grow_end_%d" % r["i"]]
            ramp_end = a + float(r["grower"]["alloc_s"]) + 0.2
            handled = [t for t, m in journal if a <= t < ramp_end and m.startswith("balance_when_")]
            for x, y in zip(handled, handled[1:]):
                if y - x >= 0.4:
                    applied = any(x - 0.01 <= t <= x + 0.05 and m.startswith("stat: xenfree=") for t, m in journal)
                    act, pref, reqs = balance_at(journal, x)
                    shrunk = sum(1 for k, v in reqs.items() if k in act and v < act[k])
                    moved = sum(abs(v - act[k]) for k, v in reqs.items() if k in act) >> 20
                    gset = next((t for t, m in journal if x < t <= y and m.startswith("mem-set domain %s " % grower)), None)
                    print("%s repeat %d: pause %.2f s from +%.2f s; the balance before it %s (its request shrank %d qubes and"
                          " moved %d MiB; the grower's mem-set came %s); grower reports during the pause: %d" % (
                              name, r["i"], y - x, x - a, "was applied" if applied else "applied nothing", shrunk, moved,
                              "%.2f s after it" % (gset - x) if gset else "not in the pause", sum(1 for t in reports if x < t < y)))
            low = next(t for t, m in journal if a <= t < b and m.startswith("balance_when_low_on_mem"))
            applied = any(low <= t <= low + 0.03 and m.startswith("stat: xenfree=") for t, m in journal)
            last = max(t for t, m in journal if a - 30 <= t < low and m.startswith("stat: dom '"))
            act, pref, reqs = balance_at(journal, last)
            over = sum(1 for k, v in reqs.items() if k in pref and v - pref[k] >= DONOR_LINE)
            decisions[(name[2], name.rsplit("-", 1)[1], applied)] += 1
            lines.append("%s repeat %d: first low-memory decision %s at +%.2f s; qubes 10 MiB or more over their preferred memory"
                         " after the balance before it: %d" % (name, r["i"], "applied" if applied else "dropped", low - a, over))
    print("== first low-memory decision per repeat")
    for k in sorted(decisions):
        print("level %s %-7s %s: %d" % (k[0], k[1], "applied" if k[2] else "dropped", decisions[k]))
    print("\n".join(lines))


main()
