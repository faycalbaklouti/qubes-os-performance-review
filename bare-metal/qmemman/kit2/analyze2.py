#!/usr/bin/env python3
"""perf2bm qmemman A/B: extra per-window metrics for one arm.

Xen free memory (once a second), dom0 MemAvailable/pswpin/pswpout, the
distribution of gaps between applied balances, and per qube (guest sampler
qsamp.py): lowest MemAvailable, MemTotal range, pswpin/pswpout, OOM kills and
xen-balloon kthread CPU ticks (USER_HZ=100) inside [T0, T1).

Usage: analyze2.py ARMDIR GUESTDIR
GUESTDIR holds <qube>.log (qsamp.py output) and offsets.txt
(<qube> <guest_wall_minus_dom0_wall_s>). Writes ARMDIR/summary2.json.
"""
import json
import re
import statistics
import sys
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")


def pct(values, p):
    v = sorted(values)
    if not v:
        return None
    k = (len(v) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return round(v[f] + (v[c] - v[f]) * (k - f), 3)


def main():
    d, g = Path(sys.argv[1]), Path(sys.argv[2])
    marks = {}
    for line in (d / "driver.log").read_text().splitlines():
        m = re.match(r"(T0|T1) mono=([\d.]+) .* wall=([\d.]+)", line)
        if m:
            marks[m[1]] = (float(m[2]), float(m[3]))
    (a, wa), (b, wb) = marks["T0"], marks["T1"]
    out = {"arm": d.name, "window_s": round(b - a, 3), "t0_wall": wa, "t1_wall": wb}

    xf, d0 = [], []
    for line in (d / "rec.txt").read_text().splitlines():
        p = line.split()
        if not p or p[0] not in ("X", "D") or not a <= float(p[1]) < b:
            continue
        if p[0] == "X":
            xf.append(int(p[2].split("=")[1]) / 1024)
        else:
            kv = dict(x.split("=") for x in p[2:])
            d0.append((int(kv["memavail_kb"]), int(kv["pswpin"]), int(kv["pswpout"])))
    if xf:
        out["xen_free_MiB"] = {"n": len(xf), "min": round(min(xf)), "p10": round(pct(xf, 10)),
                               "median": round(statistics.median(xf)), "p90": round(pct(xf, 90)),
                               "max": round(max(xf)), "mean": round(statistics.mean(xf))}
    if d0:
        out["dom0"] = {"memavail_min_MiB": round(min(x[0] for x in d0) / 1024),
                       "pswpin": d0[-1][1] - d0[0][1], "pswpout": d0[-1][2] - d0[0][2]}

    bal = []
    for line in (d / "journal-unit.txt").read_text(errors="replace").splitlines():
        m = JRE.match(line)
        if m and a <= float(m[1]) < b and m[5].startswith("stat: xenfree="):
            bal.append(float(m[1]))
    gaps = [y - x for x, y in zip(bal, bal[1:])]
    out["balances"] = len(bal)
    if gaps:
        out["balance_gap_s"] = {"n": len(gaps), "min": pct(gaps, 0), "p10": pct(gaps, 10),
                                "median": pct(gaps, 50), "p90": pct(gaps, 90), "max": pct(gaps, 100),
                                "lt_1s": sum(1 for x in gaps if x < 1),
                                "lt_4.9s": sum(1 for x in gaps if x < 4.9)}

    offs = {}
    if (g / "offsets.txt").exists():
        for line in (g / "offsets.txt").read_text().splitlines():
            parts = line.split()
            if len(parts) >= 2:
                offs[parts[0]] = float(parts[1])
    guests = {}
    for f in sorted(g.glob("*.log")):
        q, off = f.stem, offs.get(f.stem, 0.0)
        rows = []
        for line in f.read_text().splitlines():
            p = line.split()
            if not p or p[0].startswith("#") or len(p) < 11:
                continue
            w = float(p[0]) - off
            if wa <= w < wb:
                rows.append([w] + [int(x) for x in p[2:11]])
        if not rows:
            guests[q] = None
            continue
        # w memtotal memfree memavail swaptotal swapfree pswpin pswpout oom_kill balloon_ticks
        guests[q] = {
            "samples": len(rows),
            "memavail_min_MiB": round(min(r[3] for r in rows) / 1024),
            "memtotal_min_MiB": round(min(r[1] for r in rows) / 1024),
            "memtotal_max_MiB": round(max(r[1] for r in rows) / 1024),
            "swap_used_max_MiB": round(max(r[4] - r[5] for r in rows) / 1024),
            "pswpin": rows[-1][6] - rows[0][6],
            "pswpout": rows[-1][7] - rows[0][7],
            "oom_kill": rows[-1][8] - rows[0][8],
            "balloon_ticks": rows[-1][9] - rows[0][9],
        }
    out["guests"] = guests
    valid = {q: v for q, v in guests.items() if v}
    if valid:
        busiest = max(valid, key=lambda q: valid[q]["balloon_ticks"])
        out["busiest_balloon"] = [busiest, valid[busiest]["balloon_ticks"]]
        out["guest_totals"] = {k: sum(v[k] for v in valid.values())
                               for k in ("pswpin", "pswpout", "oom_kill", "balloon_ticks")}
        out["guest_memavail_min_MiB"] = min(v["memavail_min_MiB"] for v in valid.values())
    (d / "summary2.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


main()
