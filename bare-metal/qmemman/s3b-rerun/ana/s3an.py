#!/usr/bin/env python3
"""perf2bm scenario 3 (memory short): per growth repeat of each run, whether qmemman's low-memory path ran, applied
balances, target writes, warnings, and how long and how far each qube's reported demand (meminfo-writer's used memory,
which counts swap) stayed above the memory Xen gave it (recorder samples), plus the grower's swap and OOM counters.
A repeat's window runs from its start to 10 s after it ended.
Usage: s3an.py RUNSDIR RUN...      (writes RUN/s3-summary.json)
"""
import bisect
import json
import re
import statistics
import sys
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+) ?(.*)$")
WARN = re.compile(r"Traceback|ERROR|Exception|exception|[Ff]ailed|below acceptable|too small to satisfy|"
                  r"slow transfer speed|Second request over qmemman\.sock|did not react|still holds more")


def load(d):
    marks = {m[1]: (float(m[2]), float(m[3]), m[4]) for m in map(MRE.match, (d / "scen.log").read_text(errors="replace").splitlines()) if m}
    names = {p[1]: p[0] for p in (line.split() for line in (d / "pre-xl-list.txt").read_text().splitlines()[1:]) if len(p) > 1}
    samples, meminfo, targets = [], {}, []
    for line in (d / "rec.txt").read_text().splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "S":
            samples.append((float(p[1]), {k: int(v) for k, v in (x.split("=") for x in p[2:])}))
        elif p[0] == "E" and len(p) > 3 and p[3].isdigit():
            m = re.match(r"^/local/domain/(\d+)/memory/(meminfo|target)$", p[2])
            if m and m[2] == "meminfo":
                meminfo.setdefault(m[1], []).append((float(p[1]), int(p[3])))
            elif m:
                targets.append(float(p[1]))
    journal = [(float(m[1]), m[5]) for m in map(JRE.match, (d / "journal-unit.txt").read_text(errors="replace").splitlines()) if m]
    return marks, names, samples, meminfo, targets, journal


def below_demand(samples, meminfo, a, b):
    keys = {dom: [t for t, _ in v] for dom, v in meminfo.items()}
    out = {}
    for k, (t, mem) in enumerate(samples):
        if not a <= t < b:
            continue
        dt = min(samples[k + 1][0] - t, 0.25) if k + 1 < len(samples) else 0.1
        for dom, alloc in mem.items():
            if dom not in keys:
                continue
            j = bisect.bisect_right(keys[dom], t) - 1
            if j < 0:
                continue
            short = meminfo[dom][j][1] - alloc
            if short > 0:
                o = out.setdefault(dom, [0.0, 0, 0.0])
                o[0] += dt
                o[1] = max(o[1], short)
                o[2] += short / 1024 * dt
    return out


def kv(text):
    return dict(re.findall(r"(\w+)=(\S+)", text))


def analyse(d):
    marks, names, samples, meminfo, targets, journal = load(d)
    grower = next(k for k, v in names.items() if v == "perf2bm-qm-g")
    reps = []
    i = 1
    while "grow_begin_%d" % i in marks:
        a, b = marks["grow_begin_%d" % i][0], marks["grow_end_%d" % i][0] + 10
        bd = below_demand(samples, meminfo, a, b)
        g = kv(marks["grow_end_%d" % i][2])
        ramp_end = a + float(g.get("alloc_s", g.get("alloc_3GiB_s", "0"))) + 0.2
        handled = [t for t, m in journal if a <= t < ramp_end and m.startswith("balance_when_")]
        reps.append({
            "i": i,
            "low_mem_lines": sum(1 for t, m in journal if a <= t < b and m.startswith("balance_when_low_on_mem")),
            "enough_mem_lines": sum(1 for t, m in journal if a <= t < b and m.startswith("balance_when_enough_mem")),
            "balances": sum(1 for t, m in journal if a <= t < b and m.startswith("stat: xenfree=")),
            "target_writes": sum(1 for t in targets if a <= t < b),
            "warnings": [m[:120] for t, m in journal if a <= t < b and WARN.search(m) and "too small to satisfy" not in m],
            "too_small_lines": sum(1 for t, m in journal if a <= t < b and "too small to satisfy" in m),
            "below_demand_qube_s": round(sum(v[0] for v in bd.values()), 2),
            "below_demand_max_MiB": round(max((v[1] for v in bd.values()), default=0) / 1024),
            "below_demand_MiB_s": round(sum(v[2] for v in bd.values()), 1),
            "below_demand_by_qube": {names.get(k, k).replace("perf2bm-qm-", ""): [round(v[0], 2), round(v[1] / 1024)] for k, v in bd.items()},
            "longest_pause_in_ramp_s": round(max((y - x for x, y in zip(handled, handled[1:])), default=0), 2),
            "grower_peak_alloc_MiB": round(max(mem.get(grower, 0) for t, mem in samples if a <= t < b) / 1024),
            "grower_peak_demand_MiB": round(max((v for t, v in meminfo.get(grower, []) if a <= t < b), default=0) / 1024),
            "grower": dict({k: g.get(k) for k in ("pswpin", "pswpout", "oom_kill", "py_rc", "dmesg_oom_lines")},
                           alloc_s=g.get("alloc_s", g.get("alloc_3GiB_s"))),
        })
        i += 1
    a, b = marks["armed"][0], marks["action_end"][0]
    out = {"run": d.name, "repeats": reps,
           "run_low_mem_lines": sum(1 for t, m in journal if m.startswith("balance_when_low_on_mem")),
           "run_balances": sum(1 for t, m in journal if a <= t < b and m.startswith("stat: xenfree=")),
           "run_target_writes": sum(1 for t in targets if a <= t < b),
           "run_warnings": sorted({m[:100] for t, m in journal if WARN.search(m) and "too small to satisfy" not in m}),
           "sample_interval_s": round(statistics.median(y[0] - x[0] for x, y in zip(samples, samples[1:])), 3)}
    (d / "s3-summary.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


def main():
    runs = Path(sys.argv[1])
    for name in sys.argv[2:]:
        s = analyse(runs / name)
        print("== %s: low-memory lines %d, balances %d, target writes %d, samples every %.2f s, warnings %s" % (
            name, s["run_low_mem_lines"], s["run_balances"], s["run_target_writes"], s["sample_interval_s"], s["run_warnings"]))
        for r in s["repeats"]:
            print("   repeat %d: low-mem %d enough %d balances %d writes %d | below demand %.2f qube-s, max %d MiB, %.1f MiB-s %s"
                  " | grower peak alloc %d / demand %d MiB, %s | warnings %d too-small %d" % (
                      r["i"], r["low_mem_lines"], r["enough_mem_lines"], r["balances"], r["target_writes"], r["below_demand_qube_s"],
                      r["below_demand_max_MiB"], r["below_demand_MiB_s"], r["below_demand_by_qube"], r["grower_peak_alloc_MiB"],
                      r["grower_peak_demand_MiB"], r["grower"], len(r["warnings"]), r["too_small_lines"]))


main()
