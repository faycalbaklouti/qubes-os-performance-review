#!/usr/bin/env python3
import ast
import bisect
import itertools
import json
import math
import re
import statistics
import sys
from pathlib import Path

from f3blib import ARMS, CAP_KIB, MIB, RUNS, LastValueAtOrBefore, arm_of, by_dom, load, position_of, repeats, series_of

STAT_DOM = re.compile(r"^stat: dom '(\d+)' act=(\d+) pref=(\d+) last_target=(\d+)(.*)$")
STAT_REQ = re.compile(r"^stat: xenfree=(-?\d+) memset_reqs=(\[.*\])$")
ENOUGH = re.compile(r"^balance_when_enough_mem\(xen_free_mem=(-?\d+), total_mem_pref=(\d+), total_available_mem=(-?\d+)\)")
WARN = re.compile(r"Traceback|ERROR|Exception|exception|[Ff]ailed|below acceptable|slow transfer speed|"
                  r"Second request over qmemman\.sock|did not react|still holds more|too small to satisfy")
GATE = (660.0, 714.0)
SWAP_MAX = 100.0
MEASURES = ("lift_delay_s", "write_delay_s", "below_gap_s", "below_max_MiB", "pswpout_MiB")
LABEL = {"lift_delay_s": "raise to first balance, s", "write_delay_s": "raise to target write, s", "below_gap_s": "time below reported use, s",
         "below_max_MiB": "deepest shortfall, MiB", "pswpout_MiB": "swap-out, MiB"}


def applied_balances(journal):
    out, cur = [], {}
    for t, unit, msg in journal:
        m = STAT_DOM.match(msg)
        if m:
            cur[m.group(1)] = {"act": int(m.group(2)), "pref": int(m.group(3)), "last_target": int(m.group(4))}
            continue
        m = STAT_REQ.match(msg)
        if m:
            out.append({"t": t, "stat": cur, "xenfree": int(m.group(1)), "req": dict(ast.literal_eval(m.group(2)))})
            cur = {}
    return out


def guest_sampler(path, offsets_path, name):
    rows = []
    for line in Path(path).read_text().splitlines():
        p = line.split()
        if len(p) >= 11 and re.match(r"^\d+\.\d+$", p[0]):
            rows.append((float(p[0]), [int(x) for x in p[2:11]]))
    off = 0.0
    for line in Path(offsets_path).read_text().splitlines():
        if line.startswith(name + " "):
            off = float(line.split()[1])
    return rows, off


def analyse(run, sampler):
    rows, off = sampler
    st_wall = [r[0] for r in rows]
    g = run["grower"]
    mi = by_dom(run["MI"])
    tg = [(t, kb) for t, dom, kb in run["TG"] if dom == g]
    samples = run["S"]
    st = [s[0] for s in samples]
    journal = run["J"]
    bal = applied_balances(journal)
    bal_t = [b["t"] for b in bal]
    enough = [(t, ENOUGH.match(m)) for t, u, m in journal if m.startswith("balance_when_enough_mem(")]
    enough_t = [t for t, m in enough]
    tstep = LastValueAtOrBefore(tg)
    ustep = LastValueAtOrBefore([(t, kb) for t, dom, kb in run["MI"] if dom == g])
    out = []
    for rp in repeats(run):
        a, raise_t, e = rp["begin"], rp["raise"], rp["end"]
        b = e + 10.0
        lo, hi = bisect.bisect_left(st, a), bisect.bisect_left(st, b)
        pre_used, pre_alloc = int(rp["pre_kv"]["used_kib"]), int(rp["pre_kv"]["mem_kb"])
        sk = rp["start_kv"]
        swap_start_kb = int(sk["swap_used_kB"]) if sk.get("swap_used_kB", "None").lstrip("-").isdigit() else None
        memavail_start = int(sk["memavail_kB"]) if sk.get("memavail_kB", "None").isdigit() else None
        headroom = 1500 - pre_used / 1024
        reasons = []
        if not GATE[0] <= headroom <= GATE[1]:
            reasons.append("headroom %.1f" % headroom)
        if swap_start_kb is None:
            reasons.append("no swap record")
        elif swap_start_kb / 1024 > SWAP_MAX:
            reasons.append("swap %.0f" % (swap_start_kb / 1024))
        if rp["settle_timeout"] or not rp["settled"]:
            reasons.append("not settled")
        j0 = bisect.bisect_right(st_wall, rp["raise_wall"] + off) - 1
        j1 = bisect.bisect_right(st_wall, rp["end_wall"] + 10.0 + off) - 1
        s0 = rows[j0][1] if j0 >= 0 else None
        s1 = rows[j1][1] if j1 >= 0 else None
        win = [r[1] for r in rows[max(j0, 0):j1 + 1]]
        below = below_gap = 0.0
        max_short = 0
        first_short = last_short = None
        others_below = {}
        for k in range(lo, hi):
            t, mem = samples[k]
            gap = min(samples[k + 1][0] - t, 0.25) if k + 1 < len(samples) else 0.1
            for dom, alloc in mem.items():
                rep = mi[dom].at(t) if dom in mi else None
                if rep is None:
                    continue
                if dom == g:
                    if rep > alloc:
                        below += 0.1
                        below_gap += gap
                        max_short = max(max_short, rep - alloc)
                        first_short = t - raise_t if first_short is None else first_short
                        last_short = t - raise_t
                elif rep > alloc:
                    others_below[run["names"].get(dom, dom)] = round(others_below.get(run["names"].get(dom, dom), 0) + gap, 2)
        k_lift = next((k for k, x in enumerate(bal) if x["t"] >= raise_t and x["req"].get(g, 0) > CAP_KIB * 1024), None)
        lift = bal[k_lift] if k_lift is not None else None
        kp = bisect.bisect_left(bal_t, raise_t)
        prev = bal[kp - 1] if kp > 0 else None
        write = next(((t, kb) for t, kb in tg if t >= raise_t and kb + 16384 > CAP_KIB), None)
        g_reports = [(t, kb) for t, dom, kb in run["MI"] if dom == g and a <= t < b]
        peak_use = max([kb for t, kb in g_reports] or [0])
        peak_alloc = max([mem.get(g, 0) for t, mem in samples[lo:hi]] or [0])
        exceed = next((t for t, kb in g_reports if t >= raise_t and kb > pre_alloc), None)
        alloc_cover = next((t for t, mem in samples[lo:hi] if mem.get(g, 0) >= peak_use), None)
        pts = sorted(set([a, b] + [t for t, kb in tg if a < t < b] + [t for t, kb in g_reports if a < t < b]))
        target_below = sum(y - x for x, y in zip(pts, pts[1:])
                           if tstep.at(x) is not None and ustep.at(x) is not None and tstep.at(x) < ustep.at(x))
        je = bisect.bisect_right(enough_t, raise_t) - 1
        spare = int(enough[je][1].group(3)) / MIB if je >= 0 and enough[je][1] else None
        kv = rp["end_kv"]
        rk = rp["reset_kv"]
        rec_used = ustep.at(raise_t)
        rec_target = tstep.at(raise_t)
        alloc_at = samples[bisect.bisect_right(st, raise_t) - 1][1].get(g) if bisect.bisect_right(st, raise_t) > 0 else None
        out.append({
            "run": run["name"], "series": series_of(run["name"]), "arm": arm_of(run["name"]), "pos": position_of(run["name"]),
            "rep": rp["i"], "raise_wall": rp["raise_wall"], "raise_mono": raise_t, "end_mono": e,
            "raise_to_ack_ms": round(float(rp["started_kv"].get("raise_to_ack_s", "nan")) * 1000, 2) if "raise_to_ack_s" in rp["started_kv"] else None,
            "pre_used_MiB": round(pre_used / 1024, 1), "pre_alloc_MiB": round(pre_alloc / 1024, 1),
            "pre_target_MiB": round((int(rp["pre_kv"]["target_kib"]) + 16384) / 1024, 1),
            "rec_used_MiB": round(rec_used / 1024, 1) if rec_used is not None else None,
            "rec_target_MiB": round((rec_target + 16384) / 1024, 1) if rec_target is not None else None,
            "alloc_at_raise_MiB": round(alloc_at / 1024, 1) if alloc_at is not None else None,
            "headroom_MiB": round(headroom, 2), "swap_start_MiB": round(swap_start_kb / 1024, 1) if swap_start_kb is not None else None,
            "memavail_start_MiB": round(memavail_start / 1024, 1) if memavail_start is not None else None,
            "memtotal_start_MiB": round(int(rp["ready_kv"].get("memtotal_kB", 0)) / 1024, 1),
            "valid": not reasons, "reasons": reasons, "gate_margin_MiB": round(min(headroom - GATE[0], GATE[1] - headroom), 2),
            "samp_memavail_MiB": round(s0[2] / 1024, 1) if s0 else None, "samp_memfree_MiB": round(s0[1] / 1024, 1) if s0 else None,
            "samp_swap_MiB": round((s0[3] - s0[4]) / 1024, 1) if s0 else None,
            "samp_pswpout_MiB": round((s1[6] - s0[6]) * 4 / 1024, 1) if s0 and s1 else None,
            "samp_pswpin_MiB": round((s1[5] - s0[5]) * 4 / 1024, 1) if s0 and s1 else None,
            "samp_swap_max_MiB": round(max(w[3] - w[4] for w in win) / 1024, 1) if win else None,
            "samp_memavail_min_MiB": round(min(w[2] for w in win) / 1024, 1) if win else None,
            "samp_oom": (s1[7] - s0[7]) if s0 and s1 else None,
            "reset_before_MiB": round(int(rk["swap_used_before_kB"]) / 1024, 1) if "swap_used_before_kB" in rk else None,
            "reset_after_kB": int(rk["swap_used_after_kB"]) if "swap_used_after_kB" in rk else None,
            "reset_s": float(rk["reset_s"]) if "reset_s" in rk else None, "reset_rc": rk.get("reset_rc"), "reset_qvm_rc": rk.get("qvm_run_rc"),
            "reset_devices": rk.get("devices_after"),
            "use_down_wait_s": float(rp["down_kv"].get("waited_s", "nan")),
            "settle_wait_s": float(rp["settled_kv"].get("waited_s", "nan")),
            "gate_wait_s": float(rp["gate_kv"]["waited_s"]) if rp["has_gate"] else None,
            "gate_used_MiB": round(int(rp["gate_kv"]["used_kib"]) / 1024, 1) if rp["has_gate"] and rp["gate_kv"].get("used_kib", "").isdigit() else None,
            "cap_to_raise_s": round(raise_t - rp["cap_mono"], 1) if rp["cap_mono"] else None,
            "since_prev_balance_s": round(raise_t - prev["t"], 3) if prev else None,
            "lift_delay_s": round(lift["t"] - raise_t, 3) if lift else None,
            "lift_req_MiB": round(lift["req"][g] / MIB) if lift else None,
            "lift_used_seen_MiB": round(lift["stat"][g]["pref"] / 1.3 / MIB) if lift and g in lift["stat"] else None,
            "write_delay_s": round(write[0] - raise_t, 3) if write else None,
            "written_target_MiB": round((write[1] + 16384) / 1024) if write else None,
            "lift_to_write_s": round(write[0] - lift["t"], 3) if write and lift else None,
            "use_passes_alloc_s": round(exceed - raise_t, 3) if exceed else None,
            "below_s": round(below, 2), "below_gap_s": round(below_gap, 2), "below_max_MiB": round(max_short / 1024),
            "below_max_exact_MiB": round(max_short / 1024, 1),
            "first_below_s": round(first_short, 2) if first_short is not None else None,
            "last_below_s": round(last_short, 2) if last_short is not None else None,
            "others_below": others_below, "target_below_use_s": round(target_below, 3),
            "alloc_cover_s": round(alloc_cover - a, 3) if alloc_cover else None,
            "pswpout_MiB": round(int(kv.get("pswpout", 0)) * 4 / 1024), "pswpout_exact_MiB": round(int(kv.get("pswpout", 0)) * 4 / 1024, 1),
            "pswpin_MiB": round(int(kv.get("pswpin", 0)) * 4 / 1024, 1),
            "oom_kill": int(kv.get("oom_kill", -1)), "dmesg_oom": int(kv.get("dmesg_oom_lines", -1)), "py_rc": kv.get("py_rc"),
            "qvm_run_rc": kv.get("qvm_run_rc"), "alloc_3GiB_s": float(kv.get("alloc_3GiB_s", "nan")),
            "memtotal_ramp_end_MiB": round(int(kv.get("memtotal_ramp_end_kB", 0)) / 1024),
            "memavail_after_MiB": round(int(kv.get("memavail_after_kB", 0)) / 1024),
            "peak_use_MiB": round(peak_use / 1024), "peak_alloc_MiB": round(peak_alloc / 1024),
            "balances": sum(1 for x in bal if a <= x["t"] < b), "target_writes": sum(1 for t, dom, kb in run["TG"] if a <= t < b),
            "low_lines": sum(1 for t, u, m in journal if a <= t < b and m.startswith("balance_when_low_on_mem(")),
            "warn_lines": sum(1 for t, u, m in journal if a <= t < b and WARN.search(m)),
            "tracebacks": sum(1 for t, u, m in journal if a <= t < b and "Traceback" in m),
            "spare_before_MiB": round(spare) if spare is not None else None,
        })
    finals = {}
    for label in ("final",):
        mk = run["marks"].get("swapreset_" + label)
        if mk:
            finals = {"before_MiB": round(int(mk["kv"].get("swap_used_before_kB", 0)) / 1024, 1), "after_kB": int(mk["kv"].get("swap_used_after_kB", -1)),
                      "reset_s": float(mk["kv"].get("reset_s", "nan")), "rc": mk["kv"].get("reset_rc"), "qvm": mk["kv"].get("qvm_run_rc")}
    return out, finals


def exact_p(x, y):
    obs = abs(statistics.mean(x) - statistics.mean(y))
    pool = list(x) + list(y)
    hits = total = 0
    for c in itertools.combinations(range(len(pool)), len(x)):
        cs = set(c)
        xa = [pool[k] for k in c]
        ya = [pool[k] for k in range(len(pool)) if k not in cs]
        total += 1
        if abs(statistics.mean(xa) - statistics.mean(ya)) >= obs - 1e-12:
            hits += 1
    return hits / total, total


def t_cdf(t, v):
    c = math.gamma((v + 1) / 2) / (math.sqrt(v * math.pi) * math.gamma(v / 2))
    n = 4000
    h = abs(t) / n
    s = 0.0
    for i in range(n + 1):
        x = i * h
        w = 1 if i in (0, n) else (4 if i % 2 else 2)
        s += w * c * (1 + x * x / v) ** (-(v + 1) / 2)
    area = s * h / 3
    return 0.5 + area if t >= 0 else 0.5 - area


def t_quantile(p, v):
    lo, hi = 0.0, 200.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if t_cdf(mid, v) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def welch_ci(x, y):
    if len(x) < 2 or len(y) < 2:
        return None
    vx, vy = statistics.variance(x) / len(x), statistics.variance(y) / len(y)
    d = statistics.mean(y) - statistics.mean(x)
    if vx + vy == 0:
        return d, d, d
    df = (vx + vy) ** 2 / ((vx ** 2 / (len(x) - 1) if vx else 0) + (vy ** 2 / (len(y) - 1) if vy else 0))
    h = t_quantile(0.975, df) * math.sqrt(vx + vy)
    return d, d - h, d + h


def fisher_two_sided(a, b, c, d):
    n1, n2, k = a + b, c + d, a + c
    def pr(x):
        return math.comb(n1, x) * math.comb(n2, k - x) / math.comb(n1 + n2, k)
    p0 = pr(a)
    return sum(pr(x) for x in range(max(0, k - n2), min(n1, k) + 1) if pr(x) <= p0 + 1e-12)


def rng3(v, nd=3):
    v = [x for x in v if x is not None]
    return "%s / %s / %s" % (round(min(v), nd), round(statistics.median(v), nd), round(max(v), nd)) if v else "-"


def group(rows, series, gated, title):
    sel = [x for x in rows if x["series"] in series]
    print("\n== %s: series %s, %s" % (title, "+".join(series), "repeats that pass the gate" if gated else "every repeat"))
    means = {}
    for arm in ARMS:
        a = [x for x in sel if x["arm"] == arm]
        c = [x for x in a if x["valid"] or not gated]
        per = {}
        for name in sorted({x["run"] for x in a}, key=RUNS.index):
            cc = [x for x in c if x["run"] == name]
            if cc:
                per[name] = {m: statistics.mean(x[m] for x in cc) for m in MEASURES}
                per[name]["n"] = len(cc)
        means[arm] = per
        print("%-7s runs %d, repeats %d, counted %d, runs with counted repeats %d (counted per run: %s) | below reported use: %d of %d | swap-out > 0: %d" % (
            arm, len({x["run"] for x in a}), len(a), len(c), len(per), [v["n"] for v in per.values()],
            sum(1 for x in c if x["below_gap_s"] > 0), len(c), sum(1 for x in c if x["pswpout_exact_MiB"] > 0)))
        for m in MEASURES:
            vals = [v[m] for v in per.values()]
            print("    %-28s repeats %-26s run means %-26s mean of run means %.3f | mean over repeats %.3f" % (
                LABEL[m], rng3([x[m] for x in c]), rng3(vals), statistics.mean(vals) if vals else float("nan"),
                statistics.mean(x[m] for x in c) if c else float("nan")))
        if c:
            print("    lift to write s %s | request MiB %s | written MiB %s | use passes the old allocation at s %s | target written before that in %d of %d | balances per repeat %s | target writes %s" % (
                rng3([x["lift_to_write_s"] for x in c]), rng3([x["lift_req_MiB"] for x in c]), rng3([x["written_target_MiB"] for x in c]),
                rng3([x["use_passes_alloc_s"] for x in c]),
                sum(1 for x in c if x["write_delay_s"] is not None and x["use_passes_alloc_s"] is not None and x["write_delay_s"] < x["use_passes_alloc_s"]), len(c),
                rng3([x["balances"] for x in c]), rng3([x["target_writes"] for x in c])))
            print("    start: reported use %s | headroom %s | MemAvailable (ready line) %s | MemAvailable (sampler) %s | MemFree (sampler) %s | swap %s | since the previous balance s %s" % (
                rng3([x["pre_used_MiB"] for x in c], 1), rng3([x["headroom_MiB"] for x in c], 1), rng3([x["memavail_start_MiB"] for x in c], 1),
                rng3([x["samp_memavail_MiB"] for x in c], 1), rng3([x["samp_memfree_MiB"] for x in c], 1), rng3([x["swap_start_MiB"] for x in c], 1),
                rng3([x["since_prev_balance_s"] for x in c])))
            print("    growth time s %s | MemTotal at the ramp end %s | swap-in %s | max swap used in the window (sampler) %s; over 340 MiB in %d | OOM %d | rc not 0: %d | others below: %s" % (
                rng3([x["alloc_3GiB_s"] for x in c]), rng3([x["memtotal_ramp_end_MiB"] for x in c]), rng3([x["pswpin_MiB"] for x in c], 1),
                rng3([x["samp_swap_max_MiB"] for x in c], 1), sum(1 for x in c if (x["samp_swap_max_MiB"] or 0) > 340),
                sum(x["oom_kill"] + x["dmesg_oom"] for x in c), sum(1 for x in c if x["py_rc"] != "0" or x["qvm_run_rc"] != "0"),
                [x["others_below"] for x in c if x["others_below"]]))
    for x, y in (("stock", "patched"), ("stock", "fix"), ("patched", "fix")):
        if len(means[x]) < 2 or len(means[y]) < 2:
            print("%s vs %s: not enough runs" % (x, y))
            continue
        for m in MEASURES:
            xs, ys = [v[m] for v in means[x].values()], [v[m] for v in means[y].values()]
            p, n = exact_p(xs, ys)
            ci = welch_ci(xs, ys)
            print("%-7s vs %-7s %-28s %.3f against %.3f | exact permutation p = %.3f (%d splits) | difference %+.3f, Welch 95%% interval %+.3f to %+.3f" % (
                x, y, LABEL[m], statistics.mean(xs), statistics.mean(ys), p, n, ci[0], ci[1], ci[2]))
        cx = [r for r in sel if r["arm"] == x and (r["valid"] or not gated)]
        cy = [r for r in sel if r["arm"] == y and (r["valid"] or not gated)]
        a, c2 = sum(1 for r in cx if r["below_gap_s"] > 0), sum(1 for r in cy if r["below_gap_s"] > 0)
        print("%-7s vs %-7s repeats below reported use %d of %d against %d of %d, Fisher exact two-sided p = %.3f (repeats are not independent)" % (
            x, y, a, len(cx), c2, len(cy), fisher_two_sided(a, len(cx) - a, c2, len(cy) - c2)))
    return means


def main():
    runs_dir, out_json = Path(sys.argv[1]), sys.argv[2]
    gdir = runs_dir / "guest-s3br"
    sampler = guest_sampler(gdir / "perf2bm-qm-g.log", gdir / "offsets.txt", "perf2bm-qm-g")
    rows = []
    finals = {}
    for name in RUNS:
        run = load(runs_dir / name)
        r, fin = analyse(run, sampler)
        rows += r
        finals[name] = fin
        print("== %s samples %d journal lines %d repeats %d" % (name, len(run["S"]), len(run["J"]), len(r)))
        for x in r:
            print("  r%d use %.1f (rec %s) alloc %.1f target %.1f (rec %s) headroom %.2f swap %s MemAvail %s (sampler %s, free %s, swap %s) %s |"
                  " reset %s->%s kB %s s rc %s/%s | waits: down %.1f settle %.1f gate %s (use %s) | prev bal %s s | lift %s s -> %s MiB | write %s s (%s MiB) |"
                  " use>alloc %s s | below %.2f s max %s MiB [%s..%s] | swap-out %s (sampler %s) in %s max used %s | growth %.3f s | bal %d writes %d warn %d" % (
                      x["rep"], x["pre_used_MiB"], x["rec_used_MiB"], x["pre_alloc_MiB"], x["pre_target_MiB"], x["rec_target_MiB"], x["headroom_MiB"],
                      x["swap_start_MiB"], x["memavail_start_MiB"], x["samp_memavail_MiB"], x["samp_memfree_MiB"], x["samp_swap_MiB"],
                      "valid" if x["valid"] else "DROPPED (%s)" % "; ".join(x["reasons"]),
                      x["reset_before_MiB"], x["reset_after_kB"], x["reset_s"], x["reset_rc"], x["reset_qvm_rc"], x["use_down_wait_s"], x["settle_wait_s"],
                      x["gate_wait_s"], x["gate_used_MiB"], x["since_prev_balance_s"], x["lift_delay_s"], x["lift_req_MiB"], x["write_delay_s"],
                      x["written_target_MiB"], x["use_passes_alloc_s"], x["below_gap_s"], x["below_max_exact_MiB"], x["first_below_s"], x["last_below_s"],
                      x["pswpout_exact_MiB"], x["samp_pswpout_MiB"], x["pswpin_MiB"], x["samp_swap_max_MiB"], x["alloc_3GiB_s"], x["balances"],
                      x["target_writes"], x["warn_lines"]))
    Path(out_json).write_text(json.dumps(rows, indent=1) + "\n")

    print("\n== comparison with the lane's per-repeat values (runs/ana*/s3r-summary.json)")
    pairs = [("lift_delay_s", "lift_delay_s", 0.0006), ("write_delay_s", "write_delay_s", 0.0006), ("grower_below_s", "below_gap_s", 0.011),
             ("grower_below_max_MiB", "below_max_MiB", 0.51), ("grower_pswpout_MiB", "pswpout_MiB", 0.01), ("balances", "balances", 0),
             ("target_writes", "target_writes", 0), ("lift_request_MiB", "lift_req_MiB", 0.51), ("peak_used_MiB", "peak_use_MiB", 0.51),
             ("alloc_cover_s", "alloc_cover_s", 0.0006), ("target_below_use_s", "target_below_use_s", 0.0011)]
    for sub in ("ana", "ana-12", "ana-34", "ana-34-all", "ana-1234", "ana-123", "ana-3"):
        f = runs_dir / sub / "s3r-summary.json"
        if not f.exists():
            print("  %s: no summary" % sub)
            continue
        lane = json.loads(f.read_text())
        cells = diffs = 0
        valid_diff = 0
        for lr in lane["repeats"]:
            mr = next((x for x in rows if x["run"] == lr["run"] and x["rep"] == lr["i"]), None)
            if mr is None:
                print("  %s: no match for %s r%d" % (sub, lr["run"], lr["i"]))
                continue
            for lk, mk, tol in pairs:
                cells += 1
                lv, mv = lr.get(lk), mr.get(mk)
                if lv is None and mv is None:
                    continue
                if lv is None or mv is None or abs(float(lv) - float(mv)) > tol + 1e-9:
                    diffs += 1
                    print("  DIFF %s %s r%d %s: lane %s mine %s" % (sub, lr["run"], lr["i"], lk, lv, mv))
            ls = lr["start"]
            for lk, mv, tol in (("used_MiB", mr["pre_used_MiB"], 0.51), ("swap_MiB", mr["swap_start_MiB"], 0.51), ("memavail_MiB", mr["memavail_start_MiB"], 0.51),
                                ("headroom_MiB", mr["headroom_MiB"], 0.51)):
                cells += 1
                if ls.get(lk) is None or mv is None or abs(float(ls[lk]) - float(mv)) > tol + 1e-9:
                    diffs += 1
                    print("  DIFF %s %s r%d start.%s: lane %s mine %s" % (sub, lr["run"], lr["i"], lk, ls.get(lk), mv))
            cells += 1
            if bool(ls["valid"]) != bool(mr["valid"]):
                valid_diff += 1
                print("  DIFF %s %s r%d valid: lane %s mine %s (%s)" % (sub, lr["run"], lr["i"], ls["valid"], mr["valid"], mr["reasons"]))
            sr = lr.get("swap_reset") or {}
            for lk, mv in (("swap_used_before_kB", None if mr["reset_before_MiB"] is None else mr["reset_before_MiB"] * 1024), ("swap_used_after_kB", mr["reset_after_kB"])):
                if lk in sr and sr[lk] is not None:
                    cells += 1
                    if mv is None or abs(float(sr[lk]) - float(mv)) > 60:
                        diffs += 1
                        print("  DIFF %s %s r%d reset.%s: lane %s mine %s" % (sub, lr["run"], lr["i"], lk, sr[lk], mv))
        print("  %s: repeats %d, rule %s | cells compared %d, differing %d, gate verdicts differing %d" % (sub, len(lane["repeats"]), lane.get("rule"), cells, diffs, valid_diff))
        for t in lane["groups"].get("tests", [])[:0]:
            pass

    main_rows = [x for x in rows if x["series"] != "D"]
    print("\n== swap resets (the four series: one before each repeat, one after the last repeat of each run)")
    rs = [x for x in main_rows]
    print("before each repeat: %d resets | rc not 0: %d | qvm-run rc not 0: %d | swap before MiB %s | swap left after, kB: max %d | time s %s | devices after: %s" % (
        len(rs), sum(1 for x in rs if x["reset_rc"] != "0"), sum(1 for x in rs if x["reset_qvm_rc"] != "0"), rng3([x["reset_before_MiB"] for x in rs], 1),
        max(x["reset_after_kB"] for x in rs), rng3([x["reset_s"] for x in rs]), sorted({x["reset_devices"] for x in rs})))
    fs = [finals[n] for n in RUNS if series_of(n) != "D" and finals[n]]
    print("after the last repeat: %d resets | rc not 0: %d | swap before MiB %s | left after kB max %d | time s %s" % (
        len(fs), sum(1 for f in fs if f["rc"] != "0" or f["qvm"] != "0"), rng3([f["before_MiB"] for f in fs], 1), max(f["after_kB"] for f in fs), rng3([f["reset_s"] for f in fs])))
    print("at the raise: used swap from the ready line MiB %s; from the guest sampler MiB %s; repeats with any used swap at the raise: ready line %d, sampler %d of %d" % (
        rng3([x["swap_start_MiB"] for x in rs], 1), rng3([x["samp_swap_MiB"] for x in rs], 1), sum(1 for x in rs if x["swap_start_MiB"] > 0),
        sum(1 for x in rs if (x["samp_swap_MiB"] or 0) > 0), len(rs)))
    print("swap-out: the guest script's counter against the guest sampler's over the same window: largest difference %.1f MiB; reported use at the raise, mark against recorder: largest difference %.1f MiB; target at the raise over the cap: %d; allocation at the raise MiB %s" % (
        max(abs(x["pswpout_exact_MiB"] - x["samp_pswpout_MiB"]) for x in rs if x["samp_pswpout_MiB"] is not None),
        max(abs(x["pre_used_MiB"] - x["rec_used_MiB"]) for x in rs if x["rec_used_MiB"] is not None),
        sum(1 for x in rs if x["rec_target_MiB"] is not None and x["rec_target_MiB"] > 1500.01), rng3([x["alloc_at_raise_MiB"] for x in rs], 1)))
    print("repeats without a recorded report or target before the raise (recorder started with the run): report %d, target %d; pre mark target over the cap: %d" % (
        sum(1 for x in rs if x["rec_used_MiB"] is None), sum(1 for x in rs if x["rec_target_MiB"] is None), sum(1 for x in rs if x["pre_target_MiB"] > 1500.01)))

    print("\n== the gate, per series and arm")
    for s in ("D", "1", "2", "3", "4"):
        sel = [x for x in rows if x["series"] == s]
        if not sel:
            continue
        dropped = [x for x in sel if not x["valid"]]
        gw = [x["gate_wait_s"] for x in sel if x["gate_wait_s"] is not None]
        print("series %s: repeats %d, counted %d (%s), dropped %d (%s) | dropped: headroom %s, reasons other than headroom: %d, reported use %s, MemAvailable %s | counted: headroom %s, use %s, MemAvailable %s | gate wait: %s" % (
            s, len(sel), len(sel) - len(dropped), ", ".join("%s %d" % (a, sum(1 for x in sel if x["arm"] == a and x["valid"])) for a in ARMS),
            len(dropped), ", ".join("%s %d" % (a, sum(1 for x in dropped if x["arm"] == a)) for a in ARMS),
            rng3([x["headroom_MiB"] for x in dropped], 1), sum(1 for x in dropped if any(not r.startswith("headroom") for r in x["reasons"])),
            rng3([x["pre_used_MiB"] for x in dropped], 1), rng3([x["memavail_start_MiB"] for x in dropped], 1),
            rng3([x["headroom_MiB"] for x in sel if x["valid"]], 1), rng3([x["pre_used_MiB"] for x in sel if x["valid"]], 1),
            rng3([x["memavail_start_MiB"] for x in sel if x["valid"]], 1),
            "none" if not gw else "median %.1f s, at the 90 s limit %d of %d, max %.1f" % (statistics.median(gw), sum(1 for w in gw if w >= 89.9), len(gw), max(gw))))
        per_run = {}
        for x in sel:
            per_run.setdefault(x["run"], []).append("v" if x["valid"] else "-")
        print("   per run (v counted, - dropped): %s" % " ".join("%s:%s" % (k.replace("s3br", ""), "".join(v)) for k, v in per_run.items()))
    near = [x for x in main_rows if abs(x["headroom_MiB"] - GATE[0]) < 1.0 or abs(x["headroom_MiB"] - GATE[1]) < 1.0]
    print("repeats within 1 MiB of a gate bound: %s" % [(x["run"], x["rep"], x["headroom_MiB"], "counted" if x["valid"] else "dropped", x["below_gap_s"], x["below_max_MiB"]) for x in near])
    c_all = [x for x in main_rows if x["valid"]]
    c34 = [x for x in c_all if x["series"] in ("3", "4")]
    for label, c in (("counted repeats, all four series", c_all), ("counted repeats, series 3 and 4", c34)):
        print("%s (%d): headroom %s | swap %s | MemAvailable %s | reported use %s" % (
            label, len(c), rng3([x["headroom_MiB"] for x in c], 1), rng3([x["swap_start_MiB"] for x in c], 1),
            rng3([x["memavail_start_MiB"] for x in c], 1), rng3([x["pre_used_MiB"] for x in c], 1)))

    m34 = group(rows, ("3", "4"), True, "PRIMARY SET")
    group(rows, ("3", "4"), False, "ALL REPEATS OF THE PRIMARY SERIES")
    group(rows, ("1", "2"), True, "SERIES 1 AND 2")
    group(rows, ("1", "2"), False, "SERIES 1 AND 2, EVERY REPEAT")
    group(rows, ("1", "2", "3", "4"), True, "POOLED")
    group(rows, ("1", "2", "3", "4"), False, "POOLED, EVERY REPEAT")
    group(rows, ("D",), False, "DRY SERIES")

    print("\n== every repeat of the four series by arm: below reported use and swap-out")
    for arm in ARMS:
        a = [x for x in main_rows if x["arm"] == arm]
        short = [(x["run"].replace("s3br", ""), x["rep"], x["below_gap_s"], x["below_max_MiB"], "counted" if x["valid"] else "dropped", x["headroom_MiB"]) for x in a if x["below_gap_s"] > 0]
        print("%s: %d repeats, below reported use in %d | %s" % (arm, len(a), len(short), short if len(short) <= 12 else "%d repeats, shortfall MiB %s" % (len(short), rng3([s[3] for s in short]))))

    print("\n== runs in time order (series 3 and 4): position, arm, counted repeats, run means")
    for name in RUNS:
        if series_of(name) not in ("3", "4"):
            continue
        v = m34[arm_of(name)].get(name)
        r0 = next(x for x in rows if x["run"] == name)
        print("  %s pos %d %-7s counted %s | %s" % (name, position_of(name), arm_of(name), v["n"] if v else 0,
                                                    " | ".join("%s %.3f" % (LABEL[m].split(",")[0], v[m]) for m in MEASURES) if v else "-"))

    print("\n== is a tighter start state behind the swap-out? counted repeats of series 3 and 4")
    for arm in ARMS:
        c = [x for x in c34 if x["arm"] == arm]
        xs, ys = [x["memavail_start_MiB"] for x in c], [x["pswpout_exact_MiB"] for x in c]
        if len(c) > 2 and statistics.pstdev(xs) > 0 and statistics.pstdev(ys) > 0:
            mx, my = statistics.mean(xs), statistics.mean(ys)
            corr = sum((p - mx) * (q - my) for p, q in zip(xs, ys)) / (len(xs) * statistics.pstdev(xs) * statistics.pstdev(ys))
        else:
            corr = float("nan")
        ws, wy = [x["write_delay_s"] for x in c], ys
        if len(c) > 2 and statistics.pstdev(ws) > 0 and statistics.pstdev(wy) > 0:
            mw = statistics.mean(ws)
            corr2 = sum((p - mw) * (q - statistics.mean(wy)) for p, q in zip(ws, wy)) / (len(ws) * statistics.pstdev(ws) * statistics.pstdev(wy))
        else:
            corr2 = float("nan")
        print("  %s: correlation of MemAvailable at the start with swap-out %.2f; of the target write time with swap-out %.2f (n=%d)" % (arm, corr, corr2, len(c)))
    pool = [x for x in main_rows if x["arm"] in ("stock", "fix") and x["series"] in ("3", "4")]
    late = [x for x in pool if x["write_delay_s"] >= 0.6]
    early = [x for x in pool if x["write_delay_s"] < 0.6]
    print("  stock and fix, every repeat of series 3 and 4: target written before 0.6 s: %d repeats, swap-out MiB %s, below use in %d | at 0.6 s or later: %d repeats, swap-out MiB %s, below use in %d" % (
        len(early), rng3([x["pswpout_exact_MiB"] for x in early], 1), sum(1 for x in early if x["below_gap_s"] > 0),
        len(late), rng3([x["pswpout_exact_MiB"] for x in late], 1), sum(1 for x in late if x["below_gap_s"] > 0)))


main()
