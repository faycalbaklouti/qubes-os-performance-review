#!/usr/bin/env python3
import statistics
import sys
from pathlib import Path

from f3blib import ARMS, RUNS, arm_of, load, repeats, series_of

runs_dir = Path(sys.argv[1])


def rng3(v, nd=3):
    v = [x for x in v if x is not None]
    return "%s / %s / %s" % (round(min(v), nd), round(statistics.median(v), nd), round(max(v), nd)) if v else "-"


out = {a: [] for a in ARMS}
share = {a: [] for a in ARMS}
for name in RUNS:
    if series_of(name) == "D":
        continue
    arm = arm_of(name)
    run = load(runs_dir / name)
    spans = []
    start = None
    last = None
    for t, unit, msg in run["J"]:
        if msg.startswith("stat: xenfree="):
            if start is not None:
                spans.append((start, last if last is not None else start))
            start, last = t, None
        elif msg.startswith("mem-set domain") and start is not None:
            last = t
        elif msg.startswith("balance_when_") and start is not None and last is not None:
            spans.append((start, last))
            start, last = None, None
    if start is not None:
        spans.append((start, last if last is not None else start))
    a0, a1 = run["marks"]["armed"]["mono"], run["marks"]["action_end"]["mono"]
    busy = sum(min(e, a1) - max(s, a0) for s, e in spans if e > a0 and s < a1)
    share[arm].append(busy / (a1 - a0))
    for rp in repeats(run):
        r = rp["raise"]
        inside = next(((s, e) for s, e in spans if s <= r < e), None)
        nxt = next((s for s, e in spans if s > r), None)
        out[arm].append(
            {"run": name, "rep": rp["i"], "inside": inside is not None, "remaining": None if inside is None else inside[1] - r,
             "took": None if inside is None else inside[1] - inside[0], "next_start": None if nxt is None else nxt - r})

print("== was the daemon applying a balance when the raise arrived? (a balance lasts from its stat line to its last mem-set line)")
for arm in ARMS:
    v = out[arm]
    ins = [x for x in v if x["inside"]]
    print("%-7s raises %d | inside a balance: %d | time left in that balance s %s | that balance took s %s | share of the run time spent applying balances: %s" % (
        arm, len(v), len(ins), rng3([x["remaining"] for x in ins]), rng3([x["took"] for x in ins]), rng3(share[arm], 3)))
    for x in ins[:40]:
        if arm != "stock":
            print("     %s r%d: %.3f s left, the balance took %.3f s, next applied balance %.3f s after the raise" % (
                x["run"], x["rep"], x["remaining"], x["took"], x["next_start"] if x["next_start"] is not None else -1))
