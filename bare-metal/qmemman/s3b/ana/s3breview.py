#!/usr/bin/env python3
"""perf2bm scenario 3b, review round (written after both reviews, on the fetched data only): per repeat, the grower's
used swap and MemAvailable before the raise (guest sampler, and grow3gw.py's memavail_before_kB), when its reported use
passed its 1484 MiB allocation, the donor wait of the lift balance (journal: stat: line to the grower's mem-set) with
the requested and the written target, which report preceded the lift balance, and the donor-wait warnings in the scored
window with their times; then swap-out splits, permutation tests over repeats and over run means, and series totals.
Usage: s3breview.py RUNSDIR GUESTDIR RUN...
"""
import itertools
import json
import random
import re
import statistics
import sys
from pathlib import Path

ALLOC_KIB = 1519616
CAP = 1500 * 1024 * 1024
MIB = 1024 * 1024
JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+) ?(.*)$")
REQ = re.compile(r"\('(\d+)', (\d+)\)")


def kv(text):
    return dict(re.findall(r"(\w+)=(\S+)", text))


def guest_samples(gdir):
    off = next(float(p[1]) for p in (l.split() for l in (gdir / "offsets.txt").read_text().splitlines()) if p[0] == "perf2bm-qm-g")
    rows = []
    for line in (gdir / "perf2bm-qm-g.log").read_text().splitlines():
        p = line.split()
        if len(p) >= 11 and not p[0].startswith("#"):
            rows.append((float(p[0]) - off, int(p[4]), int(p[5]) - int(p[6])))
    return rows


def repeat_rows(d, samples):
    marks = {m[1]: (float(m[2]), float(m[3]), m[4]) for m in map(MRE.match, (d / "scen.log").read_text(errors="replace").splitlines()) if m}
    names = {p[0]: p[1] for p in (x.split() for x in (d / "pre-xl-list.txt").read_text().splitlines()[1:]) if len(p) > 1}
    ids = {v: k.replace("perf2bm-qm-", "") for k, v in names.items()}
    g = names["perf2bm-qm-g"]
    meminfo = []
    for line in (d / "rec.txt").read_text().splitlines():
        p = line.split()
        if len(p) > 3 and p[0] == "E" and p[3].isdigit():
            m = re.match(r"^/local/domain/(\d+)/memory/meminfo$", p[2])
            if m:
                meminfo.append((float(p[1]), m[1], int(p[3])))
    journal = [(float(m[1]), m[5]) for m in map(JRE.match, (d / "journal-unit.txt").read_text(errors="replace").splitlines()) if m]
    arm = d.name.split("-")[-1]
    out = []
    i = 1
    while "grow_begin_%d" % i in marks:
        raise_t, raise_wall = marks["raise_%d" % i][0], marks["raise_%d" % i][1]
        end = marks["grow_end_%d" % i][0] + 10
        ge = kv(marks["grow_end_%d" % i][2])
        before = [s for s in samples if s[0] <= raise_wall]
        swap_kib = before[-1][2] if before else None
        lift = next((k for k, (t, msg) in enumerate(journal)
                     if t >= raise_t and msg.startswith("stat: xenfree=") and int(dict(REQ.findall(msg)).get(g, 0)) > CAP), None)
        r = {"run": d.name, "arm": arm, "i": i,
             "swap_before_MiB": round(swap_kib / 1024) if swap_kib is not None else None,
             "memavail_before_MiB": round(int(ge["memavail_before_kB"]) / 1024),
             "pswpout_MiB": round(int(ge["pswpout"]) * 4 / 1024),
             "pass_alloc_s": round(next((t for t, dom, v in meminfo if dom == g and t >= raise_t and v > ALLOC_KIB), float("nan")) - raise_t, 3),
             "pre_used_MiB": round(int(kv(marks["pre_%d" % i][2])["used_kib"]) / 1024)}
        if lift is not None:
            t_stat, msg = journal[lift]
            asked = int(dict(REQ.findall(msg))[g])
            ms = next(((t, int(m.split()[-1])) for t, m in journal[lift + 1:] if m.startswith("mem-set domain %s " % g)), None)
            bw = max((t for t, m in journal[:lift] if m.startswith("balance_when_")), default=None)
            trig = max(((t, dom) for t, dom, v in meminfo if bw is not None and t <= bw), default=(None, None))
            r.update({"asked_MiB": round(asked / MIB), "written_MiB": round(ms[1] / MIB) if ms else None,
                      "donor_wait_s": round(ms[0] - t_stat, 3) if ms else None,
                      "ran_out": bool(ms and ms[1] < asked),
                      "trigger": ids.get(trig[1], trig[1]), "trigger_age_ms": round((bw - trig[0]) * 1000, 1) if trig[0] else None})
        warn = [(round(t - raise_t, 2), "still holds" if "still holds more" in m else "did not react")
                for t, m in journal if raise_t <= t < end and ("still holds more" in m or "did not react" in m)]
        r["warnings"] = warn
        out.append(r)
        i += 1
    return out


def perm_p(x, y, n=200000, seed=1):
    obs = abs(statistics.mean(x) - statistics.mean(y))
    pool, rnd, hits = list(x) + list(y), random.Random(seed), 0
    for _ in range(n):
        rnd.shuffle(pool)
        if abs(statistics.mean(pool[:len(x)]) - statistics.mean(pool[len(x):])) >= obs - 1e-12:
            hits += 1
    return (hits + 1) / (n + 1)


def exact_p(x, y):
    obs = abs(statistics.mean(x) - statistics.mean(y))
    pool = list(x) + list(y)
    splits = list(itertools.combinations(range(len(pool)), len(x)))
    hits = sum(1 for c in splits if abs(statistics.mean([pool[k] for k in c]) - statistics.mean([pool[k] for k in range(len(pool)) if k not in c])) >= obs - 1e-12)
    return hits / len(splits), len(splits)


def spread(v):
    v = [x for x in v if x is not None]
    return "%s / %s / %s" % (min(v), round(statistics.median(v), 3), max(v)) if v else "-"


def main():
    runs, gdir = Path(sys.argv[1]), Path(sys.argv[2])
    samples = guest_samples(gdir)
    rows = []
    for name in sys.argv[3:]:
        rows += repeat_rows(runs / name, samples)
    for r in rows:
        print("%-15s r%d swap %s memavail %s pre_used %s pass_alloc %s | asked %s written %s wait %s ran_out %s | trigger %s (%s ms) | swapout %s | warnings %s" % (
            r["run"], r["i"], r["swap_before_MiB"], r["memavail_before_MiB"], r["pre_used_MiB"], r["pass_alloc_s"],
            r.get("asked_MiB"), r.get("written_MiB"), r.get("donor_wait_s"), r.get("ran_out"), r.get("trigger"),
            r.get("trigger_age_ms"), r["pswpout_MiB"], r["warnings"]))
    for mode, tag in (("start", "s3b1-|s3b2-"), ("short", "s3bR-")):
        sel = [r for r in rows if re.match(tag, r["run"])]
        print("== mode %s" % mode)
        for arm in ("stock", "patched"):
            a = [r for r in sel if r["arm"] == arm]
            print("   %s: %d repeats | swap before %s | memavail before %s | pass alloc %s | donor wait %s | ran out %d | asked %s | written %s | triggers %s | warnings total %d, per repeat %s, did-not-react %d" % (
                arm, len(a), spread([r["swap_before_MiB"] for r in a]), spread([r["memavail_before_MiB"] for r in a]),
                spread([r["pass_alloc_s"] for r in a]), spread([r.get("donor_wait_s") for r in a]),
                sum(1 for r in a if r.get("ran_out")), spread([r.get("asked_MiB") for r in a]), spread([r.get("written_MiB") for r in a]),
                {k: sum(1 for r in a if r.get("trigger") == k) for k in sorted({r.get("trigger") for r in a}, key=str)},
                sum(len(r["warnings"]) for r in a), spread([len(r["warnings"]) for r in a]),
                sum(1 for r in a for w in r["warnings"] if w[1] == "did not react")))
    sel = [r for r in rows if re.match("s3b1-|s3b2-", r["run"])]
    planned = [r for r in sel if r["memavail_before_MiB"] < 800]
    cushion = [r for r in sel if r["memavail_before_MiB"] >= 800]
    for label, part in (("planned headroom (memavail < 800 MiB)", planned), ("cushion (memavail >= 800 MiB)", cushion)):
        for arm in ("stock", "patched"):
            a = [r for r in part if r["arm"] == arm]
            print("== %s, %s: %d repeats %s, swap before %s, memavail %s, swap-out total %d MiB (%s), swapped in %d" % (
                label, arm, len(a), sorted({"%s r%d" % (r["run"], r["i"]) for r in a}) if len(a) < 7 else "", spread([r["swap_before_MiB"] for r in a]),
                spread([r["memavail_before_MiB"] for r in a]), sum(r["pswpout_MiB"] for r in a), spread([r["pswpout_MiB"] for r in a]),
                sum(1 for r in a if r["pswpout_MiB"] > 0)))
    st = [r["pswpout_MiB"] for r in sel if r["arm"] == "stock"]
    pr = [r["pswpout_MiB"] for r in sel if r["arm"] == "patched"]
    print("== swap-out, 32 repeats: permutation p = %.3f" % perm_p(pr, st))
    s3b = {r["run"]: json.loads((runs / r["run"] / "s3b-summary.json").read_text()) for r in sel}
    by_run = {}
    for name, s in s3b.items():
        reps = s["repeats"]
        by_run[name] = {"arm": s["arm"], "swap": statistics.mean(rr["grower_pswpout_MiB"] for rr in reps),
                        "below": statistics.mean(rr["grower_below_s"] for rr in reps),
                        "short": statistics.mean(rr["grower_below_max_MiB"] for rr in reps),
                        "write": statistics.mean(rr["write_delay_s"] for rr in reps)}
    for key in ("swap", "below", "short", "write"):
        x = [v[key] for v in by_run.values() if v["arm"] == "patched"]
        y = [v[key] for v in by_run.values() if v["arm"] == "stock"]
        p, n = exact_p(x, y)
        print("== run means (%s): PR %s | stock %s | exact permutation p = %.3f over %d splits" % (
            key, [round(v, 3) for v in x], [round(v, 3) for v in y], p, n))
    for ser in ("s3b1-", "s3b2-"):
        for arm in ("stock", "patched"):
            reps = [rr for name, s in s3b.items() if name.startswith(ser) and s["arm"] == arm for rr in s["repeats"]]
            print("== %s %s: swap-out %d MiB, time below use %.2f s, repeats with zero swap-out %d" % (
                ser, arm, sum(rr["grower_pswpout_MiB"] for rr in reps), sum(rr["grower_below_s"] for rr in reps),
                sum(1 for rr in reps if rr["grower_pswpout_MiB"] == 0)))


main()
