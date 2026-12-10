#!/usr/bin/env python3
"""Build the A/B tables from fetched kit results.

Usage: abtable.py RESULTS_DIR [--out AB-TABLE.md] [--csv per-ring.csv]

RESULTS_DIR is results/<host>/ as written by `bbkit fetch` or `bbkit run`: one
directory per test run named <timestamp>-<test letter>-<label>, each with
env.txt, log.txt (RESULT lines) and, for test a, the per-window raw files
w<N>.t0/t1.{rings,cx,stat,irq}.
"""
import argparse
import csv
import glob
import os
import re
import statistics
import sys
from collections import defaultdict

TEST_NAMES = {
    "a": "(a) idle wake-ups and C-states",
    "b": "(b) checksummed I/O",
    "c": "(c) parameter change and online resize while idle",
    "d": "(d) qvm-block attach/detach",
    "e": "(e) HVM stubdomain and pvgrub hand-over",
    "f": "(f) dom0 memory pressure",
    "g": "(g) halted ring vs freezer",
    "h": "(h) S3 capability",
}
IRQ_RE = re.compile(r"timer|callfunc|resched|CAL|RES|LOC|IPI|spinlock", re.I)


def read_env(run):
    env = {}
    try:
        with open(os.path.join(run, "env.txt")) as fh:
            for line in fh:
                k, sep, v = line.rstrip("\n").partition("=")
                if sep:
                    env.setdefault(k, v)
    except FileNotFoundError:
        pass
    return env


def read_status(run):
    try:
        with open(os.path.join(run, "STATUS")) as fh:
            return fh.read().strip()
    except FileNotFoundError:
        return "missing"


def result_lines(run):
    out = []
    try:
        with open(os.path.join(run, "log.txt")) as fh:
            for line in fh:
                if line.startswith("RESULT "):
                    fields = line.split()
                    kv = dict(f.split("=", 1) for f in fields[2:] if "=" in f)
                    out.append((fields[1], kv))
    except FileNotFoundError:
        pass
    return out


def read_rings(path):
    rings = {}
    with open(path) as fh:
        for line in fh:
            f = line.split()
            if len(f) < 8:
                continue
            rings[f[1]] = {
                "t": float(f[0]), "dom": f[2], "dev": f[3], "ring": f[4],
                "cs": int(f[5]) + int(f[6]),
                "runs": int(f[9]) if len(f) > 9 else 0,
            }
    return rings


def read_domains(path):
    names, vcpus = {}, {}
    try:
        with open(path) as fh:
            for line in fh:
                f = line.split()
                if len(f) >= 3:
                    names[f[0]], vcpus[f[0]] = f[1], f[2]
    except FileNotFoundError:
        pass
    return names, vcpus


def read_cx(path):
    cpus, cpu, state = {}, None, None
    try:
        with open(path) as fh:
            for line in fh:
                m = re.match(r"cpu id\s*:\s*(\d+)", line)
                if m:
                    cpu = int(m.group(1))
                    cpus[cpu] = {}
                    continue
                if cpu is None:
                    continue
                m = re.match(r"(C\d+)\s*:\s*transition\s*\[\s*(\d+)\s*\]", line)
                if m:
                    state = m.group(1)
                    cpus[cpu]["t" + state] = int(m.group(2))
                    continue
                m = re.match(r"\s+residency\s+\[\s*(\d+)\s*ms\]", line)
                if m and state:
                    cpus[cpu][state] = int(m.group(1))
                    state = None
                    continue
                m = re.match(r"((?:pc|cc)\d+)\s*:\s*\[\s*(\d+)\s*ms\]", line)
                if m:
                    cpus[cpu][m.group(1)] = int(m.group(2))
    except FileNotFoundError:
        pass
    return cpus


def read_ctxt(path):
    try:
        with open(path) as fh:
            for line in fh:
                if line.startswith("ctxt "):
                    return int(line.split()[1])
    except FileNotFoundError:
        pass
    return None


def read_irq(path):
    out = {}
    try:
        with open(path) as fh:
            lines = fh.read().splitlines()
    except FileNotFoundError:
        return out
    if not lines:
        return out
    ncpu = len(lines[0].split())
    for line in lines[1:]:
        label, _, rest = line.partition(":")
        f = rest.split()
        counts = [int(x) for x in f[:ncpu] if x.isdigit()]
        name = " ".join(f[len(counts):]) or label.strip()
        if IRQ_RE.search(name) or IRQ_RE.search(label):
            out[label.strip() + " " + name] = sum(counts)
    return out


def pct(vals, p):
    if not vals:
        return float("nan")
    v = sorted(vals)
    k = (len(v) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def window_number(path):
    return int(re.search(r"/w(\d+)\.t0\.rings$", path).group(1))


def idle_run(run, per_ring_rows, from_window=1):
    names, vcpus = read_domains(os.path.join(run, "domains.txt"))
    rates, totals, ctxt_rates, secs = [], [], [], []
    cstate = defaultdict(list)
    pkg = defaultdict(list)
    irq = defaultdict(list)
    win = defaultdict(list)
    windows = sorted((w for w in glob.glob(os.path.join(run, "w*.t0.rings")) if window_number(w) >= from_window),
                     key=window_number)
    for w0 in windows:
        p = w0[: -len(".t0.rings")]
        r0, r1 = read_rings(w0), read_rings(p + ".t1.rings")
        dn, dv = read_domains(p + ".domains")
        names.update(dn)
        vcpus.update(dv)
        total = 0.0
        span = []
        wrates = []
        by_vcpus = defaultdict(list)
        for pid, a in r0.items():
            b = r1.get(pid)
            if not b or b["t"] <= a["t"]:
                continue
            dt = b["t"] - a["t"]
            span.append(dt)
            rate = (b["cs"] - a["cs"]) / dt
            rates.append(rate)
            wrates.append(rate)
            by_vcpus[vcpus.get(a["dom"], "?")].append(rate)
            total += rate
            per_ring_rows.append({
                "run": os.path.basename(run), "window": os.path.basename(p),
                "domid": a["dom"], "qube": names.get(a["dom"], "?"),
                "vcpus": vcpus.get(a["dom"], "?"), "dev": a["dev"], "ring": a["ring"],
                "wakeups_per_s": round(rate, 4),
                "runs_per_s": round((b["runs"] - a["runs"]) / dt, 4),
            })
        totals.append(total)
        if wrates:
            win["mean"].append(statistics.mean(wrates))
            win["total"].append(total)
            win["zero_pct"].append(100.0 * sum(1 for r in wrates if r == 0) / len(wrates))
            win["max"].append(max(wrates))
            for vc, rs in by_vcpus.items():
                win[f"mean_vcpus_{vc}"].append(statistics.mean(rs))
        if span:
            secs.append(statistics.median(span))
        c0, c1 = read_ctxt(p + ".t0.stat"), read_ctxt(p + ".t1.stat")
        if c0 is not None and c1 is not None and span:
            ctxt_rates.append((c1 - c0) / statistics.median(span))
            win["ctxt"].append(ctxt_rates[-1])
        x0, x1 = read_cx(p + ".t0.cx"), read_cx(p + ".t1.cx")
        wc = defaultdict(list)
        entries = 0
        ncpu = 0
        for cpu, s0 in x0.items():
            s1 = x1.get(cpu, {})
            cs = {k: s1[k] - s0[k] for k in s0 if k.startswith("C") and k in s1}
            entries += sum(s1[k] - s0[k] for k in s0 if k.startswith("t") and k != "tC0" and k in s1)
            tot = sum(cs.values())
            if tot > 0:
                ncpu += 1
                for k, v in cs.items():
                    wc[k].append(100.0 * v / tot)
                    if cpu == min(x0):
                        win[f"cpu0_{k}"].append(100.0 * v / tot)
        for k, v in wc.items():
            if len(v) == ncpu:
                cstate[k].append(statistics.mean(v))
        if x0 and span:
            win["idle_entries"].append(entries / statistics.median(span))
            if cpu == min(x0) and span:
                for k in s0:
                    if k.startswith(("pc", "cc")) and k in s1:
                        pkg[k].append(100.0 * (s1[k] - s0[k]) / (1000.0 * statistics.median(span)))
                        win[k.upper()].append(pkg[k][-1])
        for k, v in wc.items():
            if len(v) == ncpu:
                win[k].append(statistics.mean(v))
        i0, i1 = read_irq(p + ".t0.irq"), read_irq(p + ".t1.irq")
        for k in i0:
            if k in i1 and span:
                irq[k].append((i1[k] - i0[k]) / statistics.median(span))
    return {
        "windows": len(windows),
        "rings": len(rates) // max(len(windows), 1),
        "rates": rates,
        "total": statistics.mean(totals) if totals else float("nan"),
        "ctxt": statistics.mean(ctxt_rates) if ctxt_rates else float("nan"),
        "secs": statistics.mean(secs) if secs else float("nan"),
        "cstate": {k: statistics.mean(v) for k, v in cstate.items()},
        "pkg": {k: statistics.mean(v) for k, v in pkg.items()},
        "irq": {k: statistics.mean(v) for k, v in irq.items()},
        "win": win,
    }


def spread(vals, nd=2):
    if not vals:
        return "-"
    return f"{fmt(statistics.mean(vals), nd)} ({fmt(min(vals), nd)}-{fmt(max(vals), nd)})"


def fmt(x, nd=2):
    return "-" if x != x else f"{x:.{nd}f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--out")
    ap.add_argument("--csv")
    ap.add_argument("--from-window", type=int, default=1,
                    help="test a: use only windows N and later of each run (e.g. 3 to skip post-boot I/O)")
    args = ap.parse_args()
    out_md = args.out or os.path.join(args.results, "AB-TABLE.md")
    out_csv = args.csv or os.path.join(args.results, "per-ring.csv")

    runs = sorted(d for d in glob.glob(os.path.join(args.results, "*-*-*")) if os.path.isdir(d))
    by_test = defaultdict(list)
    for run in runs:
        m = re.match(r"\d{8}T\d{6}Z-([a-h])-(.+)$", os.path.basename(run))
        if m:
            by_test[m.group(1)].append((run, m.group(2)))
    if not by_test:
        sys.exit(f"no test runs under {args.results}")

    md = [f"# A/B results: {os.path.basename(os.path.abspath(args.results))}", ""]
    md.append("Arms are kit builds of the same source tree: `stock` (no patch), `p1` (patch 1/2 only), "
              "`patched` (series v3); `distro` is the signed Qubes module. "
              "Wake-ups are voluntary + involuntary context switches of each ring thread per second.")
    md.append("")
    per_ring = []
    if "a" in by_test:
        md += [f"## {TEST_NAMES['a']}", ""]
        if args.from_window > 1:
            md += [f"Only windows {args.from_window} and later of each run are used.", ""]
        rows = []
        for run, label in by_test["a"]:
            env = read_env(run)
            r = idle_run(run, per_ring, args.from_window)
            rows.append((label, env, r, read_status(run)))
        cnames = sorted({k for _, _, r, _ in rows for k in r["cstate"]}, key=lambda s: int(s[1:]))
        pnames = sorted({k for _, _, r, _ in rows for k in r["pkg"]})
        hdr = ["arm (label)", "module", "kernel", "status", "rings", "windows x s",
               "mean wakeups/s per ring", "median", "p95", "max", "all rings wakeups/s", "dom0 ctxt/s"]
        hdr += [f"{c} %" for c in cnames] + [f"{p.upper()} %" for p in pnames]
        md.append("| " + " | ".join(hdr) + " |")
        md.append("|" + "---|" * len(hdr))
        for label, env, r, st in rows:
            line = [label, env.get("module_variant", "?"), env.get("kernel", "?"), st.split()[0],
                    str(r["rings"]), f"{r['windows']} x {fmt(r['secs'], 0)}",
                    fmt(statistics.mean(r["rates"]) if r["rates"] else float("nan"), 3),
                    fmt(pct(r["rates"], 50), 3), fmt(pct(r["rates"], 95), 3),
                    fmt(max(r["rates"]) if r["rates"] else float("nan"), 3),
                    fmt(r["total"], 1), fmt(r["ctxt"], 0)]
            line += [fmt(r["cstate"].get(c, float("nan"))) for c in cnames]
            line += [fmt(r["pkg"].get(p, float("nan"))) for p in pnames]
            md.append("| " + " | ".join(line) + " |")
        md += ["", "C-state columns: share of time in each state over the window (xenpm get-cpuidle-states "
               "deltas), mean over the physical CPUs, only for states every CPU has; states only some CPUs "
               "have are reported per CPU 0 in the table below. PC/CC columns: package/core "
               "residency of the first CPU's package as % of wall time (absent when Xen reports none).", ""]
        by_var = defaultdict(lambda: {"runs": 0, "win": defaultdict(list), "rings": set()})
        for label, env, r, st in rows:
            v = by_var[env.get("module_variant", "?")]
            v["runs"] += 1
            v["rings"].add(r["rings"])
            for k, vals in r["win"].items():
                v["win"][k].extend(vals)
        keys = ["mean", "total", "zero_pct", "max"]
        keys += sorted(k for v in by_var.values() for k in v["win"] if k.startswith("mean_vcpus_"))
        keys += ["ctxt", "idle_entries"] + [f"C{i}" for i in range(10) if any(f"C{i}" in v["win"] for v in by_var.values())]
        keys += [f"cpu0_C{i}" for i in range(10) if any(f"cpu0_C{i}" in v["win"] for v in by_var.values())]
        keys += sorted({k for v in by_var.values() for k in v["win"] if k.startswith(("PC", "CC"))})
        keys = list(dict.fromkeys(keys))
        label_of = {"mean": "wake-ups/s per ring", "total": "all rings, wake-ups/s",
                    "zero_pct": "% of rings with 0 wake-ups in the window", "max": "busiest ring, wake-ups/s",
                    "ctxt": "dom0 context switches/s",
                    "idle_entries": "physical CPU idle entries/s, all CPUs (xenpm transitions)"}
        md += ["Per module variant, all windows of all runs: mean (min-max over windows).", "",
               "| metric | " + " | ".join(f"{n} ({by_var[n]['runs']} runs, {len(by_var[n]['win']['mean'])} windows, rings {'/'.join(map(str, sorted(by_var[n]['rings'])))})" for n in sorted(by_var)) + " |",
               "|---|" + "---|" * len(by_var)]
        for k in keys:
            name = label_of.get(k)
            if name is None and k.startswith("mean_vcpus_"):
                name = f"wake-ups/s per ring, {k[len('mean_vcpus_'):]}-vCPU qubes"
            if name is None and k.startswith("cpu0_"):
                name = f"CPU 0 {k[5:]} share of time, %"
            if name is None and k.startswith("C"):
                name = f"{k} share of CPU time (mean over CPUs), %"
            if name is None:
                name = f"{k} package/core residency, % of wall time"
            nd = 0 if k in ("ctxt", "total", "idle_entries") else (3 if k.startswith("mean") or k == "max" else 2)
            md.append(f"| {name} | " + " | ".join(spread(by_var[n]["win"].get(k, []), nd) for n in sorted(by_var)) + " |")
        variant_of = {os.path.basename(run): read_env(run).get("module_variant", "?") for run, _ in by_test["a"]}
        per_disk = defaultdict(lambda: defaultdict(list))
        for row in per_ring:
            per_disk[(row["vcpus"], row["dev"])][variant_of.get(row["run"], "?")].append(row["wakeups_per_s"])
        variants = sorted({v for d in per_disk.values() for v in d})
        md += ["", "Per disk and qube size: wake-ups/s per ring, mean over rings and windows "
               "(min-max over ring-windows), and ring-windows with 0 wake-ups.", "",
               "| qube vCPUs | disk | " + " | ".join(variants) + " |", "|---|---|" + "---|" * len(variants)]
        for (vc, dev) in sorted(per_disk):
            cells = []
            for v in variants:
                vals = per_disk[(vc, dev)].get(v, [])
                cells.append(f"{spread(vals, 3)}, {sum(1 for x in vals if x == 0)}/{len(vals)} zero" if vals else "-")
            md.append(f"| {vc} | {dev} | " + " | ".join(cells) + " |")
        md.append("")
        irq_keys = sorted({k for _, _, r, _ in rows for k in r["irq"]})
        if irq_keys:
            md += ["Interrupts and IPIs per second (dom0 /proc/interrupts):", "",
                   "| line | " + " | ".join(l for l, _, _, _ in rows) + " |",
                   "|---|" + "---|" * len(rows)]
            for k in irq_keys:
                md.append(f"| {k} | " + " | ".join(fmt(r["irq"].get(k, float("nan")), 1) for _, _, r, _ in rows) + " |")
            md.append("")
    for t in sorted(by_test):
        if t == "a":
            continue
        md += [f"## {TEST_NAMES[t]}", ""]
        rows = []
        keys = []
        for run, label in by_test[t]:
            env = read_env(run)
            res = result_lines(run)
            problems = 0
            try:
                with open(os.path.join(run, "kernel-problems.txt")) as fh:
                    problems = sum(1 for _ in fh)
            except FileNotFoundError:
                pass
            if not res:
                res = [(t, {})]
            for _, kv in res:
                for k in kv:
                    if k not in keys and k not in ("label", "variant"):
                        keys.append(k)
                rows.append((label, env.get("module_variant", kv.get("variant", "?")), read_status(run).split()[0], problems, kv))
        hdr = ["arm (label)", "module", "status", "kernel problem lines"] + keys
        md.append("| " + " | ".join(hdr) + " |")
        md.append("|" + "---|" * len(hdr))
        for label, variant, st, problems, kv in rows:
            md.append("| " + " | ".join([label, variant, st, str(problems)] + [kv.get(k, "") for k in keys]) + " |")
        md.append("")
    with open(out_md, "w") as fh:
        fh.write("\n".join(md) + "\n")
    if per_ring:
        with open(out_csv, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(per_ring[0]))
            w.writeheader()
            w.writerows(per_ring)
    print("\n".join(md))
    print(f"\nwrote {out_md}" + (f" and {out_csv}" if per_ring else ""), file=sys.stderr)


if __name__ == "__main__":
    main()
