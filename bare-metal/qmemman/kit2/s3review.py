#!/usr/bin/env python3
"""perf2bm scenario 3, review round: independent checks, from the raw files, of the numbers that the two reviews of
the scenario 3 section brought in (written after both reviews and the data were seen).
Usage: s3review.py RUNSDIR INSTALLED_PACKAGE_DIR   (the directory that contains qubes/qmemman/algo.py)
"""
import ast
import bisect
import itertools
import json
import math
import random
import re
import sys
import types
from pathlib import Path

RUNS = ["s3A-1-stock", "s3A-2-patched", "s3A-3-stock", "s3A-4-patched", "s3A2-1-patched", "s3A2-2-stock",
        "s3A2-3-patched", "s3A2-4-stock", "s3B-1-stock", "s3B-2-patched", "s3B-3-stock", "s3B-4-patched",
        "s3C-1-stock", "s3C-2-patched", "s3C-3-stock", "s3C-4-patched"]
MIB = 1 << 20
LEFT = 50 * MIB
LINE = 10 * MIB
UNDER_PREF = 15 * MIB
THRESHOLD = 150 * MIB
QUBE_MAX = 4096000 * 1024
JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+) ?(.*)$")
STAT_DOM = re.compile(r"^stat: dom '(\d+)' act=(\d+) pref=(\d+) last_target=(\d+)")
STAT_REQ = re.compile(r"^stat: xenfree=(-?\d+) memset_reqs=(\[.*\])$")
MEMSET = re.compile(r"^mem-set domain (\d+) to (-?\d+)$")
ENOUGH = re.compile(r"^balance_when_enough_mem\(xen_free_mem=(-?\d+), total_mem_pref=(\d+), total_available_mem=(-?\d+)\)")
LOW = re.compile(r"^balance_when_low_on_mem\(xen_free_mem=(-?\d+), total_mem_pref_acceptors=(\d+), "
                 r"donors=(\[.*?\]), acceptors=(\[.*?\])\)")
QREXEC = re.compile(r"^qrexec: ([^:]+): (\S+) -> (\S+): (allowed|denied)")
CONF = re.compile(r"MIN_PREFMEM=(\d+) DOM0_MEM_BOOST=(\d+) CACHE_FACTOR=([\d.]+)")


def mib(x):
    return x / MIB


def spread(v, fmt="%.0f"):
    return (fmt + "-" + fmt) % (min(v), max(v)) if v else "-"


def load(d):
    marks = {}
    for line in (d / "scen.log").read_text(errors="replace").splitlines():
        m = MRE.match(line)
        if m:
            marks[m[1]] = (float(m[2]), float(m[3]), dict(re.findall(r"(\w+)=(\S+)", m[4])))
    names = {}
    for line in (d / "pre-xl-list.txt").read_text().splitlines()[1:]:
        p = line.split()
        if len(p) > 1:
            names[p[1]] = "dom0" if p[0] == "Domain-0" else p[0].replace("perf2bm-qm-", "")
    samples, meminfo = [], []
    for line in (d / "rec.txt").read_text(errors="replace").splitlines():
        p = line.split()
        if not p or p[0] not in ("S", "E"):
            continue
        if p[0] == "S":
            samples.append((float(p[1]), {k: int(v) * 1024 for k, v in (x.split("=") for x in p[2:])}))
        elif len(p) > 3 and p[3].isdigit():
            m = re.match(r"^/local/domain/(\d+)/memory/meminfo$", p[2])
            if m:
                meminfo.append((float(p[1]), m[1], int(p[3]) * 1024))
    journal = [(float(m[1]), m[5]) for m in map(JRE.match, (d / "journal-unit.txt").read_text(errors="replace").splitlines()) if m]
    journal_all = [(float(m[1]), m[5]) for m in map(JRE.match, (d / "journal-all.txt").read_text(errors="replace").splitlines()) if m]
    reps = []
    i = 1
    while "grow_begin_%d" % i in marks:
        reps.append((i, marks["grow_begin_%d" % i][0], marks["grow_end_%d" % i][0], marks["grow_end_%d" % i][2]))
        i += 1
    run = {"name": d.name, "level": d.name[2], "series": d.name[2:].split("-")[0], "arm": d.name.rsplit("-", 1)[1],
           "marks": marks, "names": names, "dom": {v: k for k, v in names.items()}, "S": samples, "St": [s[0] for s in samples],
           "MI": meminfo, "J": journal, "JA": journal_all, "reps": reps,
           "summary": json.loads((d / "s3-summary.json").read_text())["repeats"]}
    run["g"] = run["dom"]["g"]
    run["blocks"] = blocks(journal)
    run["mi_by_dom"] = {}
    for t, dom, v in meminfo:
        run["mi_by_dom"].setdefault(dom, ([], []))
        run["mi_by_dom"][dom][0].append(t)
        run["mi_by_dom"][dom][1].append(v)
    return run


def blocks(journal):
    out, cur = [], None
    for t, msg in journal:
        if msg.startswith("balance_when_enough_mem(") or msg.startswith("balance_when_low_on_mem("):
            cur = {"t": t, "kind": "low" if msg.startswith("balance_when_low") else "enough",
                   "m": ENOUGH.match(msg) or LOW.match(msg), "stat": {}, "req": None, "xenfree": None}
            out.append(cur)
        elif cur is not None:
            m = STAT_DOM.match(msg)
            if m:
                cur["stat"][m[1]] = {"act": int(m[2]), "pref": int(m[3]), "last_target": int(m[4])}
            m = STAT_REQ.match(msg)
            if m:
                cur["xenfree"], cur["req"] = int(m[1]), ast.literal_eval(m[2])
    return out


def report_at(run, dom, t):
    ts, vs = run["mi_by_dom"].get(dom, ([], []))
    j = bisect.bisect_right(ts, t) - 1
    return vs[j] if j >= 0 else None


def sample_at(run, t):
    k = bisect.bisect_right(run["St"], t) - 1
    return run["S"][max(k, 0)][1]


def window_of(run, t):
    for i, a, e, kv in run["reps"]:
        if a <= t < e + 10:
            return i, a, e, kv
    return None


def position(runs, t):
    for run in runs:
        if run["marks"]["armed"][0] <= t <= run["marks"]["action_end"][0]:
            for i, a, e, kv in run["reps"]:
                if a <= t < e + 10:
                    return "%s, inside the scored window of repeat %d (+%.1f s)" % (run["name"], i, t - a)
                if t < a:
                    return "%s, %.1f s before repeat %d" % (run["name"], a - t, i)
            return "%s, %.1f s after the last scored window" % (run["name"], t - run["reps"][-1][2] - 10)
    later = [r for r in runs if t < r["marks"]["armed"][0]]
    if later:
        run = min(later, key=lambda r: r["marks"]["armed"][0])
        return "%s, %.1f s before the daemon was armed" % (run["name"], run["marks"]["armed"][0] - t)
    return "after the last run"


def rules(req, last_target, pref, xenfree):
    changes = [(d, m - last_target[d]) for d, m in req]
    transfer = sum(abs(c) for d, c in changes)
    net = sum(c for d, c in changes)
    urgent = LEFT - xenfree > UNDER_PREF or any(0 < last_target[d] < pref[d] and c > UNDER_PREF for d, c in changes)
    stock_value = transfer + abs(xenfree - LEFT)
    patched_value = transfer + abs(net)
    return {"stock": urgent or stock_value > THRESHOLD, "patched": urgent or patched_value > THRESHOLD, "urgent": urgent,
            "transfer": transfer, "net": net, "stock_value": stock_value, "patched_value": patched_value}


def reconstruct_low(run, b, algo):
    prev = max((x for x in run["blocks"] if x["req"] is not None and x["t"] < b["t"]), key=lambda x: x["t"])
    last_target = {d: s["last_target"] for d, s in prev["stat"].items()}
    for t, msg in run["J"]:
        if prev["t"] <= t < b["t"]:
            m = MEMSET.match(msg)
            if m and m[1] in last_target:
                last_target[m[1]] = int(m[2])
    pref, reported_since = {}, []
    for d, s in prev["stat"].items():
        ts, vs = run["mi_by_dom"].get(d, ([], []))
        j = bisect.bisect_right(ts, b["t"] + 0.002) - 1
        if j >= 0 and ts[j] > prev["t"] + 0.002:
            dom = types.SimpleNamespace(domid=d, mem_used=vs[j], mem_max=QUBE_MAX if d != "0" else 2 ** 45)
            pref[d] = algo.pref_mem(dom)
            reported_since.append(d)
        else:
            pref[d] = s["pref"]
    xen_free_arg, tmpa = int(b["m"][1]), int(b["m"][2])
    donors, acceptors = ast.literal_eval(b["m"][3]), ast.literal_eval(b["m"][4])
    if len(acceptors) == 1:
        pref[acceptors[0]] = tmpa
    mem = sample_at(run, b["t"])
    doms = {d: types.SimpleNamespace(domid=d, mem_actual=max(mem.get(d, 0), last_target[d]),
                                     mem_max=QUBE_MAX if d != "0" else 2 ** 45) for d in prev["stat"]}
    real_pref = algo.pref_mem
    algo.pref_mem = lambda dom: pref[dom.domid]
    try:
        req = algo.balance_when_low_on_mem(doms, xen_free_arg, tmpa, donors, acceptors)
    finally:
        algo.pref_mem = real_pref
    over = [d for d in donors if doms[d].mem_actual - pref[d] >= LINE]
    return req, last_target, pref, xen_free_arg + LEFT, over, reported_since


def perm_test(x, y, n_mc=200000, seed=20261210):
    allv = list(x) + list(y)
    obs = abs(sum(y) - sum(x))
    if math.comb(len(allv), len(x)) <= 200000:
        hits = total = 0
        for idx in itertools.combinations(range(len(allv)), len(x)):
            sx = sum(allv[i] for i in idx)
            total += 1
            hits += abs(sum(allv) - 2 * sx) >= obs - 1e-9
        return hits / total, "exact"
    rng = random.Random(seed)
    hits = 0
    for _ in range(n_mc):
        rng.shuffle(allv)
        hits += abs(sum(allv[len(x):]) - sum(allv[:len(x)])) >= obs - 1e-9
    return hits / n_mc, "%d shuffles" % n_mc


def fisher_two_sided(a, n1, b, n2):
    k, n = a + b, n1 + n2

    def p(x):
        return math.comb(n1, x) * math.comb(n2, k - x) / math.comb(n, k)

    obs = p(a)
    return sum(p(x) for x in range(max(0, k - n2), min(k, n1) + 1) if p(x) <= obs + 1e-12)


def main():
    runs_dir, inst = Path(sys.argv[1]), sys.argv[2]
    sys.path.insert(0, inst)
    import qubes.qmemman.algo as algo
    runs = [load(runs_dir / n) for n in RUNS]
    for t, msg in runs[0]["J"]:
        m = CONF.search(msg)
        if m:
            algo.MIN_PREFMEM, algo.DOM0_MEM_BOOST, algo.CACHE_FACTOR = int(m[1]), int(m[2]), float(m[3])
            print("daemon config from the journal: MIN_PREFMEM=%s DOM0_MEM_BOOST=%s CACHE_FACTOR=%s" % (m[1], m[2], m[3]))
            break

    print("\n== 1. update-check calls (qubes.NotifyUpdates) in dom0's journal, the qubes' boot times and uptimes")
    off = {}
    gdir = runs_dir / "guest-s3"
    for line in (gdir / "offsets.txt").read_text().splitlines():
        p = line.split()
        if len(p) >= 2:
            off[p[0].replace("perf2bm-qm-", "")] = float(p[1])
    boot = {}
    for q in off:
        for line in (gdir / ("perf2bm-qm-%s.log" % q)).read_text().splitlines():
            p = line.split()
            if len(p) >= 11 and re.match(r"^\d+\.\d+$", p[0]):
                boot[q] = float(p[0]) - float(p[1]) - off[q]
                break
    first = min(boot.values())
    order = sorted(boot, key=boot.get)
    print("boot times (dom0 wall clock), s after the first: %s; gaps %s s" % (
        ", ".join("%s +%.1f" % (q, boot[q] - first) for q in order),
        spread([boot[b] - boot[a] for a, b in zip(order, order[1:])], "%.1f")))
    series = {}
    for run in runs:
        for t, dom, v in run["MI"]:
            series.setdefault(run["names"][dom], []).append((t, v))
    for q in series:
        series[q].sort()
    calls = {}
    for run in runs:
        w_off = run["marks"]["armed"][1] - run["marks"]["armed"][0]
        for t, msg in run["JA"]:
            m = QREXEC.match(msg)
            if m and "NotifyUpdates" in m[1]:
                calls[(round(t, 3), m[2])] = (t, m[2].replace("perf2bm-qm-", ""), run["name"], t + w_off)
    calls = sorted(calls.values())
    seen = {}
    for run in runs:
        for b in run["blocks"]:
            for d, st in b["stat"].items():
                seen.setdefault(run["names"][d], []).append((b["t"], st["pref"] / algo.CACHE_FACTOR))
    rises, starts, drops = [], [], []
    for t, q, rname, wall in calls:
        s = series[q]
        base = max([(tt, v) for tt, v in s if tt < t - 1.5] + [(tt, v) for tt, v in seen.get(q, []) if tt < t - 1.5])
        near = [(tt, v) for tt, v in s if t - 1.5 <= tt <= t + 0.05]
        peak = max(v for tt, v in near)
        t_start = next(tt for tt, v in near if v - base[1] >= 30 * MIB)
        after = [(tt, v) for tt, v in s if t + 0.05 < tt <= t + 5]
        rises.append((peak - base[1]) / MIB)
        starts.append(t - t_start)
        if after:
            drops.append((peak - after[0][1]) / MIB)
        print("  %-3s call at mono %.1f (uptime %.0f s; %s): use %.0f MiB before, rising from %.1f s before the call to %.0f MiB"
              " (+%.0f MiB; rise began: %s); first report after the call %s" % (
                  q, t, wall - boot[q], position(runs, t), base[1] / MIB, t - t_start, peak / MIB, (peak - base[1]) / MIB,
                  position(runs, t_start), "%.0f MiB at +%.1f s" % (after[0][1] / MIB, after[0][0] - t) if after else "none within 5 s"))
    print("call spacing %s s; uptime at the call %s s; rise %s MiB, beginning %s s before the call; fall after the call %s MiB" % (
        spread([b[0] - a[0] for a, b in zip(calls, calls[1:])], "%.1f"),
        spread([c[3] - boot[c[1]] for c in calls]), spread(rises), spread(starts, "%.1f"), spread(drops)))
    run = next(r for r in runs if r["name"] == "s3A-2-patched")
    i, a, e, kv = run["reps"][1]
    ramp_end = a + float(kv.get("alloc_3GiB_s", kv.get("alloc_s", "3")))
    for q in ("h8", "h9"):
        t_call = next(c[0] for c in calls if c[1] == q)
        s = series[q]
        pre = [v for tt, v in s if tt < t_call - 1.5][-1]
        now = [v for tt, v in s if tt <= ramp_end][-1]
        run_min = min(v for tt, dom, v in run["MI"] if run["names"][dom] == q)
        print("  s3A-2-patched repeat 2, end of the ramp (+%.2f s): %s reported %.0f MiB, %+.0f MiB against its use before the"
              " check and %+.0f MiB against its lowest report in the run" % (ramp_end - a, q, now / MIB, (now - pre) / MIB,
                                                                             (now - run_min) / MIB))

    print("\n== 2. the daemon's spare memory (total_available_mem of its last enough-memory line) before each growth")
    spare = {}
    for run in runs:
        en = [(b["t"], int(b["m"][3])) for b in run["blocks"] if b["kind"] == "enough" and b["m"]]
        for i, a, e, kv in run["reps"]:
            prior = [x for x in en if x[0] < a]
            spare[(run["name"], i)] = (mib(prior[-1][1]), a - prior[-1][0])
    for lev in "ABC":
        vals = sorted((v[0], k) for k, v in spare.items() if k[0][2] == lev)
        print("level %s: %s MiB (line %s s old at most); lowest: %s; second lowest: %s" % (
            lev, spread([v for v, k in vals]), "%.1f" % max(spare[k][1] for v, k in vals),
            "%.0f (%s r%d)" % (vals[0][0], vals[0][1][0], vals[0][1][1]), "%.0f (%s r%d)" % (vals[1][0], vals[1][1][0], vals[1][1][1])))
    print("before repeat 1 of each level A run: %s" % ", ".join("%s %.0f" % (run["name"], spare[(run["name"], 1)][0])
                                                            for run in runs if run["level"] == "A"))
    for ser in ("A", "A2"):
        for arm in ("stock", "patched"):
            v = [spare[(run["name"], i)][0] for run in runs if run["series"] == ser and run["arm"] == arm for i, a, e, kv in run["reps"]]
            print("series %-2s %-7s: %s MiB before its growths" % (ser, arm, spread(v)))

    print("\n== 3. level A by series: repeats with a qube below demand, time below demand, swap-out")
    for ser in ("A", "A2"):
        for arm in ("stock", "patched"):
            reps = [r for run in runs if run["series"] == ser and run["arm"] == arm for r in run["summary"]]
            print("series %-2s %-7s %d repeats: %d below demand, %.2f qube-s, swap-out %.0f MiB, deepest %d MiB" % (
                ser, arm, len(reps), sum(r["below_demand_qube_s"] > 0 for r in reps), sum(r["below_demand_qube_s"] for r in reps),
                sum(int(r["grower"]["pswpout"]) for r in reps) * 4 / 1024, max(r["below_demand_max_MiB"] for r in reps)))

    print("\n== 4. the first low-memory line against the growing qube's shortfall (0.1 s samples)")
    gap_by = {}
    for run in runs:
        g = run["g"]
        for i, a, e, kv in run["reps"]:
            low = [b["t"] for b in run["blocks"] if b["kind"] == "low" and a <= b["t"] < e + 10]
            segs, cur = [], None
            for t, mem in run["S"]:
                if not a <= t < e + 10:
                    continue
                rep = report_at(run, g, t)
                short = (rep or 0) - mem.get(g, 0)
                if short > 0:
                    if cur and t - cur[1] <= 0.15:
                        cur[1], cur[2] = t, max(cur[2], short)
                    else:
                        cur = [t, t, short]
                        segs.append(cur)
            first_low = low[0] - a if low else None
            if segs:
                first_short = segs[0][0] - a
                gap_by.setdefault((run["level"], run["arm"]), []).append((first_short - first_low, run["name"], i))
            if run["level"] == "A" and segs:
                print("  %s r%d: first low-memory line +%.2f s; shortfall %s" % (run["name"], i, first_low, "; ".join(
                    "+%.2f to +%.2f s, up to %.0f MiB" % (s0 - a, s1 - a, s2 / MIB) for s0, s1, s2 in segs)))
    for k in sorted(gap_by):
        v = sorted(gap_by[k])
        print("level %s %-7s: shortfall began %s s after the first low-memory line (repeats with a shortfall: %d); "
              "earliest: %s" % (k[0], k[1], spread([x[0] for x in v], "%+.2f"), len(v), ", ".join(
                  "%s r%d %+.2f" % (x[1], x[2], x[0]) for x in v[:2])))

    print("\n== 5. level C: the grower's first two reports, the first balance and the donor line, the first low-memory decision")
    grants = []
    for run in runs:
        if run["level"] != "C":
            continue
        g = run["g"]
        for i, a, e, kv in run["reps"]:
            ts, vs = run["mi_by_dom"][g]
            j = bisect.bisect_left(ts, a)
            first_two = [vs[j] / MIB, vs[j + 1] / MIB]
            win = [b for b in run["blocks"] if a <= b["t"] < e + 10]
            fb = next(b for b in win if b["req"] is not None)
            req = dict(fb["req"])
            holders = [d for d in fb["stat"] if d not in ("0", g) and d in req]
            excess = sorted(req[d] - fb["stat"][d]["pref"] for d in holders)
            first_low = next(b for b in win if b["kind"] == "low")
            enough_before_low = [b for b in win if b["kind"] == "enough" and b["t"] < first_low["t"]]
            next_en = [b for b in enough_before_low if b["t"] > fb["t"]]
            first_low_applied = next((b for b in win if b["kind"] == "low" and b["req"] is not None), None)
            grant = None
            if first_low_applied is not None and g in dict(first_low_applied["req"]):
                grant = (dict(first_low_applied["req"])[g] - first_low_applied["stat"][g]["last_target"]) / MIB
                grants.append(grant)
            print("  %s r%d: grower reports %.1f, %.1f MiB | first balance (%s, +%.2f s): holders %d over the line, highest %+.1f KiB"
                  " from it | enough-memory lines before the first low one: %d%s | first low-memory decision +%.2f s %s |"
                  " grower's grant in the first applied one %s" % (
                      run["name"], i, first_two[0], first_two[1], fb["kind"], fb["t"] - a, sum(x >= LINE for x in excess),
                      (excess[-1] - LINE) / 1024, len(enough_before_low),
                      "; next spare %d bytes" % int(next_en[0]["m"][3]) if next_en else "",
                      first_low["t"] - a, "applied" if first_low["req"] is not None else "dropped",
                      "%.2f MiB" % grant if grant is not None else "-"))
    print("grower's grant in the first applied low-memory balance, level C: %s MiB (%d repeats)" % (spread(grants, "%.1f"), len(grants)))
    run = next(r for r in runs if r["name"] == "s3C-4-patched")
    i, a, e, kv = run["reps"][2]
    fb = next(b for b in run["blocks"] if a <= b["t"] < e + 10 and b["req"] is not None)
    k = bisect.bisect_right(run["St"], fb["t"] + 0.05)
    t_s, mem = run["S"][k]
    diffs = {run["names"][d]: (mem.get(d, 0) - v) / 1024 for d, v in fb["req"]}
    print("s3C-4-patched r3: sample at +%.2f s after the balance at +%.2f s: Xen allocation minus target, KiB: %s" % (
        t_s - a, fb["t"] - a, ", ".join("%s %+.0f" % (q, v) for q, v in sorted(diffs.items()))))
    rest = max((b for b in run["blocks"] if b["req"] is not None and b["t"] < a), key=lambda b: b["t"])
    targets = {d: s["last_target"] for d, s in rest["stat"].items()}
    targets.update(dict(rest["req"]))
    mem0 = sample_at(run, a - 0.05)
    print("the same at rest, 0.05 s before the growth (targets of the last balance, %.1f s earlier), KiB: %s" % (
        a - rest["t"], ", ".join("%s %+.0f" % (run["names"][d], (mem0.get(d, 0) - v) / 1024) for d, v in sorted(targets.items()))))

    print("\n== 6. low-memory decisions: stock's rule and the PR's rule on the same input")
    print("(applied decisions: exact, from the logged request; dropped ones: the request rebuilt from the last applied balance,"
          " later mem-sets, reports and 0.1 s samples)")
    tally, odd, own_mismatch, flagged = {}, [], [], 0
    for run in runs:
        for b in run["blocks"]:
            if b["kind"] != "low":
                continue
            if b["req"] is not None:
                last_target = {d: s["last_target"] for d, s in b["stat"].items()}
                pref = {d: s["pref"] for d, s in b["stat"].items()}
                r = rules(b["req"], last_target, pref, b["xenfree"])
                over = None
            else:
                req, last_target, pref, xenfree, over, reported = reconstruct_low(run, b, algo)
                r = rules(req, last_target, pref, xenfree)
                flagged += bool(reported)
            key = (run["level"], run["arm"])
            c = tally.setdefault(key, {"n": 0, "applied": 0, "agree": 0, "pr_only": 0, "stock_only": 0})
            c["n"] += 1
            c["applied"] += b["req"] is not None
            own = r["patched"] if run["arm"] == "patched" else r["stock"]
            if own != (b["req"] is not None):
                own_mismatch.append((run["name"], b["t"]))
            if r["stock"] == r["patched"]:
                c["agree"] += 1
            else:
                c["pr_only" if r["patched"] else "stock_only"] += 1
                w = window_of(run, b["t"])
                req = b["req"] if b["req"] is not None else req
                odd.append("  %s r%s +%.2f s: %s; stock's value %.1f MiB, PR's value %.1f MiB (moved %.1f, net %.1f), urgent %s;"
                           " request: %s" % (
                               run["name"], w[0] if w else "-", b["t"] - w[1] if w else 0,
                               "applied" if b["req"] is not None else "dropped (rebuilt)", mib(r["stock_value"]),
                               mib(r["patched_value"]), mib(r["transfer"]), mib(r["net"]), r["urgent"],
                               " ".join("%s%+.1f" % (run["names"][d], mib(m - last_target[d])) for d, m in req)))
    for k in sorted(tally):
        print("level %s %-7s %s" % (k[0], k[1], tally[k]))
    tot = {f: sum(c[f] for c in tally.values()) for f in ("n", "applied", "agree", "pr_only", "stock_only")}
    print("all runs: %s; rebuilt decisions where a holder or dom0 reported since the last applied balance: %d" % (tot, flagged))
    print("decisions where the arm's own rule does not give the logged outcome: %d %s" % (len(own_mismatch), own_mismatch[:6]))
    print("decisions where the two rules differ:")
    print("\n".join(odd))

    print("\n== 7. enough-memory decisions of the patched daemon inside the scored windows, levels B and C")
    for lev in "BC":
        n = ap = 0
        phases = {}
        for run in runs:
            if run["level"] != lev or run["arm"] != "patched":
                continue
            applied_t = [b["t"] for b in run["blocks"] if b["req"] is not None]
            for b in run["blocks"]:
                w = window_of(run, b["t"]) if b["kind"] == "enough" else None
                if not w:
                    continue
                i, a, e, kv = w
                alloc_s = float(kv.get("alloc_s", kv.get("alloc_3GiB_s", "0")))
                ph = "ramp" if b["t"] < a + alloc_s + 0.5 else ("hold" if b["t"] < e else "after")
                phases[ph] = phases.get(ph, 0) + 1
                n += 1
                ap += b["req"] is not None
                if b["req"] is None:
                    prev = max(x for x in applied_t if x < b["t"])
                    g = run["g"]
                    grew = ((report_at(run, g, b["t"]) or 0) - (report_at(run, g, prev) or 0)) / MIB
                    print("  dropped: %s r%d +%.2f s (%s), %.2f s after the last applied balance; the grower's report changed"
                          " %+.0f MiB since then" % (run["name"], i, b["t"] - a, ph, b["t"] - prev, grew))
        print("level %s patched: %d enough-memory decisions in the windows (%s), %d applied" % (lev, n, phases, ap))

    print("\n== 8. reports from the other qubes per repeat (scored window), dom0 and the holders")
    for lev in "ABC":
        for arm in ("stock", "patched"):
            tot, hold = [], []
            for run in runs:
                if run["level"] != lev or run["arm"] != arm:
                    continue
                for i, a, e, kv in run["reps"]:
                    ev = [dom for t, dom, v in run["MI"] if a <= t < e + 10 and dom != run["g"]]
                    tot.append(len(ev))
                    hold.append(sum(1 for d in ev if d != "0"))
            print("level %s %-7s: dom0 and holders %s, holders only %s" % (lev, arm, spread(tot), spread(hold)))

    print("\n== 9. level B: the holders' preferred memory minus their used memory (preferred / CACHE_FACTOR, which is how"
          " pref_mem() computes it for a qube), at the last applied balance before the first low-memory line")
    vals, checks = [], []
    for run in runs:
        if run["level"] != "B":
            continue
        g = run["g"]
        for i, a, e, kv in run["reps"]:
            low_t = next(b["t"] for b in run["blocks"] if b["kind"] == "low" and a <= b["t"] < e + 10)
            pb = max((b for b in run["blocks"] if b["req"] is not None and b["t"] < low_t), key=lambda b: b["t"])
            holders = [d for d in pb["stat"] if d not in ("0", g)]
            pref = sum(pb["stat"][d]["pref"] for d in holders)
            vals.append((pref - pref / algo.CACHE_FACTOR) / MIB)
            for d in holders:
                rep = report_at(run, d, pb["t"] + 0.002)
                if rep is not None:
                    checks.append(abs(pb["stat"][d]["pref"] / algo.CACHE_FACTOR - rep) / 1024)
    print("level B: %s MiB over %d repeats; where a holder's last report is in the run (%d cases), preferred / %.1f differs"
          " from it by at most %.0f KiB" % (spread(vals), len(vals), len(checks), algo.CACHE_FACTOR, max(checks) if checks else -1))

    print("\n== 10. s3A2-4-stock r3: low-memory decisions, applied balances, the grower's peak allocation against its use")
    run = next(r for r in runs if r["name"] == "s3A2-4-stock")
    i, a, e, kv = run["reps"][2]
    win = [b for b in run["blocks"] if a <= b["t"] < e + 10]
    lows = [b for b in win if b["kind"] == "low"]
    print("low-memory lines at %s s, applied %d; applied balances between the first one and the end of the hold: %d;"
          " end of the hold +%.2f s; summary peak alloc %d / peak use %d MiB, pswpout %s pages" % (
              ", ".join("+%.2f" % (b["t"] - a) for b in lows), sum(b["req"] is not None for b in lows),
              sum(1 for b in win if b["req"] is not None and lows[0]["t"] <= b["t"] < e), e - a,
              run["summary"][2]["grower_peak_alloc_MiB"], run["summary"][2]["grower_peak_demand_MiB"], run["summary"][2]["grower"]["pswpout"]))

    print("\n== 11. permutation tests on the per-repeat and per-run sums (two-sided, patched minus stock)")
    for lev in "ABC":
        for key, label in (("below_demand_qube_s", "time below demand"), ("below_demand_max_MiB", "deepest shortfall"),
                           ("swap", "swap-out")):
            def val(r):
                return int(r["grower"]["pswpout"]) * 4 / 1024 if key == "swap" else float(r[key])
            st = [run for run in runs if run["level"] == lev and run["arm"] == "stock"]
            pa = [run for run in runs if run["level"] == lev and run["arm"] == "patched"]
            xs = [val(r) for run in st for r in run["summary"]]
            ys = [val(r) for run in pa for r in run["summary"]]
            p_rep, how_rep = perm_test(xs, ys)
            p_run, how_run = perm_test([sum(val(r) for r in run["summary"]) for run in st],
                                       [sum(val(r) for r in run["summary"]) for run in pa])
            print("level %s %-17s stock %.2f, patched %.2f | repeats (%d+%d, %s) p=%.3f | runs (%d+%d, %s) p=%.3f" % (
                lev, label, sum(xs), sum(ys), len(xs), len(ys), how_rep, p_rep, len(st), len(pa), how_run, p_run))
        s_any = sum(r["below_demand_qube_s"] > 0 for run in runs if run["level"] == lev and run["arm"] == "stock" for r in run["summary"])
        p_any = sum(r["below_demand_qube_s"] > 0 for run in runs if run["level"] == lev and run["arm"] == "patched" for r in run["summary"])
        n = sum(len(run["summary"]) for run in runs if run["level"] == lev and run["arm"] == "stock")
        print("level %s repeats with any shortfall: stock %d of %d, patched %d of %d, Fisher p=%.2f" % (
            lev, s_any, n, p_any, n, fisher_two_sided(s_any, n, p_any, n)))
    print("level C growths that stalled (allocation over 2 s): stock %d of 8, patched %d of 8, Fisher p=%.2f" % (
        sum(float(r["grower"]["alloc_s"]) > 2 for run in runs if run["name"].startswith("s3C") and run["arm"] == "stock" for r in run["summary"]),
        sum(float(r["grower"]["alloc_s"]) > 2 for run in runs if run["name"].startswith("s3C") and run["arm"] == "patched" for r in run["summary"]),
        fisher_two_sided(0, 8, 1, 8)))
    print("low-memory lines in all 16 runs: %d" % sum(1 for run in runs for b in run["blocks"] if b["kind"] == "low"))


main()
