#!/usr/bin/env python3
import bisect
import re
import statistics
import sys
from pathlib import Path

from f3blib import ARMS, RUNS, arm_of, load, repeats, series_of

runs_dir = Path(sys.argv[1])
CATS = [("too small to satisfy", "Xen free too small to satisfy assignments"), ("below acceptable", "Xen free below acceptable value"),
        ("still hold", "domain still holds more than assigned"), ("slow transfer", "slow transfer speed"), ("did not react", "did not react"),
        ("Second request", "second request over the socket"), ("Traceback", "traceback"), ("Preventing balloon up", "preventing balloon up"),
        ("below pref, allowing balance", "domain below pref, allowing balance"), ("balance_when_low_on_mem", "low-memory path"),
        ("do_balloon", "memory request for a new qube")]


def rng3(v, nd=2):
    v = [x for x in v if x is not None]
    return "%s / %s / %s" % (round(min(v), nd), round(statistics.median(v), nd), round(max(v), nd)) if v else "-"


per_arm = {a: {} for a in ARMS}
levels = {a: {} for a in ARMS}
nm = {a: [0, 0] for a in ARMS}
trig = {a: {} for a in ARMS}
after_write = {a: [] for a in ARMS}
swap_dev = {a: [] for a in ARMS}
J = re.compile(r"^\[\s*(\d+\.\d+)\] (\S+) ([^:\[]+)(?:\[(\d+)\])?: (.*)$")
rows, off = [], 0.0
for line in (runs_dir / "guest-s3br" / "perf2bm-qm-g.log").read_text().splitlines():
    p = line.split()
    if len(p) >= 11 and re.match(r"^\d+\.\d+$", p[0]):
        rows.append((float(p[0]), [int(x) for x in p[2:11]]))
for line in (runs_dir / "guest-s3br" / "offsets.txt").read_text().splitlines():
    if line.startswith("perf2bm-qm-g "):
        off = float(line.split()[1])
st_wall = [r[0] for r in rows]

for name in RUNS:
    if series_of(name) == "D":
        continue
    arm = arm_of(name)
    run = load(runs_dir / name)
    g = run["grower"]
    reps = repeats(run)
    wins = [(rp["raise"], rp["end"] + 10.0) for rp in reps]
    for t, unit, msg in run["J"]:
        if not any(a <= t <= b for a, b in wins):
            continue
        for needle, label in CATS:
            if needle in msg:
                per_arm[arm][label] = per_arm[arm].get(label, 0) + 1
    for line in (runs_dir / name / "journal-unit.txt").read_text(errors="replace").splitlines():
        if "Traceback" in line or "ERROR" in line:
            levels[arm]["traceback or ERROR word"] = levels[arm].get("traceback or ERROR word", 0) + 1
    cycles = set()
    for line in (runs_dir / name / "journal-all.txt").read_text(errors="replace").splitlines():
        m = J.match(line)
        if m and m.group(3).strip() == "NetworkManager" and "canceled DHCP transaction" in m.group(5):
            t = float(m.group(1))
            w = next((w for w in wins if w[0] <= t <= w[1]), None)
            if w:
                nm[arm][0] += 1
                if t - w[0] <= 1.5:
                    nm[arm][1] += 1
    mi = [(t, dom, kb) for t, dom, kb in run["MI"]]
    mi_t = [x[0] for x in mi]
    st = [s[0] for s in run["S"]]
    tg = [(t, kb) for t, dom, kb in run["TG"] if dom == g]
    for rp in reps:
        a = rp["raise"]
        first = bisect.bisect_left(mi_t, a)
        if first < len(mi):
            who = "the grower" if mi[first][1] == g else "another qube"
            trig[arm][who] = trig[arm].get(who, 0) + 1
        write = next((t for t, kb in tg if t >= a and kb + 16384 > 1500 * 1024), None)
        if write is not None:
            k = bisect.bisect_left(st, write)
            base = run["S"][max(k - 1, 0)][1].get(g, 0)
            reach = next((t for t, mem in run["S"][k:] if mem.get(g, 0) >= base + 256 * 1024), None)
            gb = None
            if reach is not None:
                k2 = bisect.bisect_left(st, reach)
                span = [(t, mem.get(g, 0)) for t, mem in run["S"][k2:k2 + 6]]
                if len(span) >= 2:
                    gb = (span[-1][1] - span[0][1]) / 1048576 / (span[-1][0] - span[0][0])
            after_write[arm].append((None if reach is None else round(reach - write, 3), None if gb is None else round(gb, 2)))
        j0 = bisect.bisect_right(st_wall, rp["raise_wall"] + off) - 1
        j1 = bisect.bisect_right(st_wall, rp["end_wall"] + 10.0 + off) - 1
        win = [r[1] for r in rows[max(j0, 0):j1 + 1]]
        if win:
            swap_dev[arm].append(max(w[3] - w[4] for w in win) / 1024)

print("== daemon log lines inside scored windows, by kind (all four series, 32 repeats per arm)")
for arm in ARMS:
    print("%-7s %s | whole-run lines with the word Traceback or ERROR: %s" % (arm, dict(sorted(per_arm[arm].items(), key=lambda kv: -kv[1])), levels[arm] or 0))
print("\n== NetworkManager DHCP retries in dom0 (every 45 s) inside scored windows: per arm, and those within 1.5 s after a raise")
for arm in ARMS:
    print("%-7s %d, within 1.5 s after a raise: %d" % (arm, nm[arm][0], nm[arm][1]))
print("\n== whose report was the first after the raise (recorder)")
for arm in ARMS:
    print("%-7s %s" % (arm, trig[arm]))
print("\n== after the target write: time until the allocation is 256 MiB higher, and the rise rate after that (GiB/s)")
for arm in ARMS:
    v = after_write[arm]
    print("%-7s time s %s | rate GiB/s %s | n %d" % (arm, rng3([x[0] for x in v], 3), rng3([x[1] for x in v]), len(v)))
print("\n== largest used swap inside the scored window (guest sampler, 1 s): repeats above the 340 MiB zram device")
for arm in ARMS:
    v = swap_dev[arm]
    print("%-7s MiB %s | above 340 MiB: %d of %d" % (arm, rng3(v, 0), sum(1 for x in v if x > 340), len(v)))
