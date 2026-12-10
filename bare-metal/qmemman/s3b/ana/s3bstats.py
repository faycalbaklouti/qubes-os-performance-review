#!/usr/bin/env python3
"""perf2bm scenario 3b, written after the data was seen: (1) exact tests of stock against PR per mode on the
s3b-summary.json repeats (Fisher's exact test on repeats with the grower below its use; a permutation test, 200000
random splits, on the difference of the mean time below use); (2) where the guests' timer-driven jobs (update check,
tmpfiles-clean; runs/guest-s3b/*-timers.txt, corrected by the offsets from collect-guest.sh) fall against each run's
scored windows (MARK wall times). Usage: s3bstats.py RUNSDIR GUESTDIR RUN...
"""
import json
import math
import random
import re
import sys
from datetime import datetime
from pathlib import Path

MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+)")
JOB = re.compile(r"^(\S+) \S+ systemd\[1\]: Starting (qubes-update-check|systemd-tmpfiles-clean)\.service")


def fisher_greater(a, b, c, d):
    """P(X >= a) for the top-left cell of [[a, b], [c, d]] with fixed margins."""
    n1, n2, k = a + b, c + d, a + c
    total = math.comb(n1 + n2, k)
    return sum(math.comb(n1, x) * math.comb(n2, k - x) for x in range(a, min(n1, k) + 1)) / total


def perm_test(x, y, n=200000, seed=1):
    obs = abs(sum(x) / len(x) - sum(y) / len(y))
    pool, rnd, hits = x + y, random.Random(seed), 0
    for _ in range(n):
        rnd.shuffle(pool)
        a, b = pool[:len(x)], pool[len(x):]
        if abs(sum(a) / len(a) - sum(b) / len(b)) >= obs - 1e-12:
            hits += 1
    return (hits + 1) / (n + 1)


def main():
    runs, gdir = Path(sys.argv[1]), Path(sys.argv[2])
    by = {}
    windows = []
    for name in sys.argv[3:]:
        s = json.loads((runs / name / "s3b-summary.json").read_text())
        by.setdefault(s["mode"], {}).setdefault(s["arm"], []).extend(r["grower_below_s"] for r in s["repeats"])
        mk = {m[1]: float(m[3]) for m in map(MRE.match, (runs / name / "scen.log").read_text().splitlines()) if m}
        i = 1
        while "grow_begin_%d" % i in mk:
            windows.append((name, i, mk["grow_begin_%d" % i], mk["grow_end_%d" % i] + 10))
            i += 1
        windows.append((name, 0, mk["armed"], mk["action_end"]))
    for mode, arms in sorted(by.items()):
        st, pr = arms.get("stock", []), arms.get("patched", [])
        a, c = sum(1 for v in pr if v > 0), sum(1 for v in st if v > 0)
        print("== mode %s: PR %d of %d repeats below use, stock %d of %d" % (mode, a, len(pr), c, len(st)))
        print("   Fisher exact, one-sided (PR more often): p = %.2e" % fisher_greater(a, len(pr) - a, c, len(st) - c))
        print("   mean time below use: PR %.3f s, stock %.3f s; permutation test, two-sided: p = %.2e" % (
            sum(pr) / len(pr), sum(st) / len(st), perm_test(pr, st)))
    offs = dict((p[0], float(p[1])) for p in (line.split() for line in (gdir / "offsets.txt").read_text().splitlines()) if len(p) >= 2)
    print("== guests' timer jobs against the runs (guest wall clock corrected by the measured offset)")
    for f in sorted(gdir.glob("perf2bm-qm-*-timers.txt")):
        q = f.name[:-len("-timers.txt")]
        for m in map(JOB.match, f.read_text(errors="replace").splitlines()):
            if not m:
                continue
            t = datetime.fromisoformat(m[1]).timestamp() - offs.get(q, 0.0)
            hits = ["%s repeat %d" % (n, i) if i else "%s (armed..action_end)" % n for n, i, a0, b0 in windows if a0 <= t < b0]
            scored = [h for h in hits if "repeat" in h]
            print("   %s %s %s: %s" % (q.replace("perf2bm-qm-", ""), m[2], datetime.utcfromtimestamp(t).strftime("%H:%M:%S.%f")[:-3],
                                       ("inside the scored window of " + ", ".join(scored)) if scored else
                                       ("inside run " + hits[0] + ", outside every scored window") if hits else "outside every run"))


main()
