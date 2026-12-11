#!/usr/bin/env python3
"""perf2bm scenario 3 (3b rerun copy: arms stock, patched and fix): per level and arm, min / median / max over all growth repeats of the s3-summary.json values
(s3an.py), and, from the guest samplers, swap and OOM counters of every qube over each run.
Usage: s3sum.py RUNSDIR GUESTDIR LEVEL[,LEVEL...] ...   (comma-joined levels are pooled, e.g. A,A2)
"""
import json
import re
import statistics
import sys
from pathlib import Path

MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+)")


def spread(v):
    return "%s / %s / %s" % (fmt(min(v)), fmt(statistics.median(v)), fmt(max(v))) if v else "-"


def fmt(x):
    return ("%.2f" % x).rstrip("0").rstrip(".") if isinstance(x, float) else str(x)


def guest_counters(gdir, wa, wb):
    offs = dict((p[0], float(p[1])) for p in (line.split() for line in (gdir / "offsets.txt").read_text().splitlines()) if len(p) >= 2)
    out = {}
    for q, off in offs.items():
        rows = []
        for line in (gdir / (q + ".log")).read_text().splitlines():
            p = line.split()
            if len(p) >= 11 and not p[0].startswith("#") and wa <= float(p[0]) - off < wb:
                rows.append([int(x) for x in p[7:10]])
        if len(rows) >= 2:
            out[q.replace("perf2bm-qm-", "")] = [rows[-1][k] - rows[0][k] for k in range(3)]
    return out


def main():
    runs, gdir = Path(sys.argv[1]), Path(sys.argv[2])
    for level in sys.argv[3:]:
        for kind in ("stock", "patched", "fix"):
            names = sorted(d.name for lv in level.split(",") for d in runs.glob("s3%s-*-%s" % (lv, kind))
                           if (d / "s3-summary.json").exists())
            reps, guests = [], []
            for n in names:
                s = json.loads((runs / n / "s3-summary.json").read_text())
                reps += s["repeats"]
                marks = {m[1]: float(m[3]) for m in map(MRE.match, (runs / n / "scen.log").read_text().splitlines()) if m}
                guests.append((n, guest_counters(gdir, marks["armed"], marks["action_end"]) if gdir.exists() else None))
            if not reps:
                continue
            col = lambda k: [r[k] for r in reps]
            gro = lambda k: [int(r["grower"][k]) for r in reps if r["grower"].get(k) not in (None, "")]
            print("== level %s, %s: %d runs %s, %d growth repeats" % (level, kind, len(names), names, len(reps)))
            print("   low-memory lines per repeat (min/median/max): %s; repeats with none: %d" % (
                spread(col("low_mem_lines")), sum(1 for r in reps if r["low_mem_lines"] == 0)))
            print("   applied balances per repeat: %s | target writes: %s" % (spread(col("balances")), spread(col("target_writes"))))
            print("   grower peak allocation MiB: %s | grower peak reported demand MiB: %s" % (
                spread(col("grower_peak_alloc_MiB")), spread(col("grower_peak_demand_MiB"))))
            print("   longest pause between handled events while the grower grew, s: %s; repeats with a pause of 0.4 s or more: %d" % (
                spread(col("longest_pause_in_ramp_s")), sum(1 for r in reps if r["longest_pause_in_ramp_s"] >= 0.4)))
            print("   below demand, qube-seconds: %s | largest shortfall MiB: %s | MiB-s: %s" % (
                spread(col("below_demand_qube_s")), spread(col("below_demand_max_MiB")), spread(col("below_demand_MiB_s"))))
            print("   below demand, sum over repeats: %.2f qube-s, %.0f MiB-s; repeats with any: %d of %d; qubes involved: %s" % (
                sum(col("below_demand_qube_s")), sum(col("below_demand_MiB_s")), sum(1 for r in reps if r["below_demand_qube_s"] > 0),
                len(reps), sorted({q for r in reps for q in r["below_demand_by_qube"]})))
            print("   grower: allocation time s %s | pswpout pages %s (sum %d = %.0f MiB) | pswpin %s | oom_kill sum %d"
                  " | dmesg OOM lines sum %d" % (
                      spread([float(x) for x in (r["grower"]["alloc_s"] for r in reps) if x]), spread(gro("pswpout")),
                      sum(gro("pswpout")), sum(gro("pswpout")) * 4 / 1024, spread(gro("pswpin")), sum(gro("oom_kill")),
                      sum(gro("dmesg_oom_lines"))))
            print("   warnings (other than 'too small to satisfy'): %d; 'too small to satisfy' lines per repeat: %s" % (
                sum(len(r["warnings"]) for r in reps), spread(col("too_small_lines"))))
            for n, g in guests:
                print("   guest counters over %s (pswpin, pswpout, oom_kill): %s" % (
                    n, "not collected" if g is None else {q: v for q, v in sorted(g.items()) if any(v)} or "all zero"))


main()
