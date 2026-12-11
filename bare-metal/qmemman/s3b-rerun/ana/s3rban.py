#!/usr/bin/env python3
"""perf2bm scenario 3b rerun: three arms, stock (qubes-core-dom0 4.3.53), patched (PR #1006 as reviewed) and fix (the
PR plus commit 3, 2ca9c03f). Per repeat: the start state and whether the repeat counts, how the raise of the grower's
maximum reached its target (first balance and target write after the raise, and the code path), and how far the
grower fell below its reported use (s3an.py's s3-summary.json, run it first). Per run: means over the repeats that
count. Per arm: spreads over runs. Statistics over runs, not repeats: exact permutation tests on run means for each
pair of arms.

Which repeats count (fixed before the rerun's data was taken): at its start the grower's headroom below the old
maximum (1500 MiB minus its reported use) must lie within TOL_MIB of the reference, 685-689 MiB (the first 3b run's
first six repeats, reported use 811-815 MiB), its used swap must be at most SWAP_MAX_MIB (the reference had 69-97 MiB;
the rerun kit empties it before every repeat), and its target must have settled at the cap.

Start state: from the rerun kit's start_state marks; for runs of the first 3b kit from the guest sampler log in
GUESTDIR (used swap at the raise) and grow3gw.py's memavail_before_kB.
Code path of the first balance that raised the grower's target, in the order of the PR's do_balance(): urgent (below
its preferred memory), timer (5 s after the previous applied balance), raised-max (fix arm only: its maximum rose since
the previous applied balance and the balance gives it more than the old maximum, the test of candidate commit 3 v3,
9371b20a; v2, 2ca9c03f, tested that its last target sat at the old maximum, which holds in every 3b repeat too),
bypass (used memory grew by more than 300 MiB);
stock runs every significant balance at once.
Usage: s3rban.py [--all] --out DIR RUNSDIR GUESTDIR|- RUN...   (--all: count every repeat; writes DIR/s3r-summary.json)
"""
import bisect
import itertools
import json
import re
import statistics
import sys
from pathlib import Path

ARMS = ("stock", "patched", "fix")
GROWER = "perf2bm-qm-g"
CAP = 1500 * 1024 * 1024
MAXMEM_NEW = 8000 * 1024 * 1024
MIB = 1024 * 1024
REF_HEADROOM_MIB = (685, 689)
TOL_MIB = 25
SWAP_MAX_MIB = 100
MEASURES = ("lift_delay_s", "write_delay_s", "grower_below_s", "grower_below_max_MiB", "grower_pswpout_MiB")
JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+) ?(.*)$")
STAT_DOM = re.compile(r"^stat: dom '(\d+)' act=(\d+) pref=(\d+) last_target=(\d+)")
STAT_XF = re.compile(r"^stat: xenfree=(-?\d+) memset_reqs=(.*)$")
REQ = re.compile(r"\('(\d+)', (\d+)\)")


def kv(text):
    return dict(re.findall(r"(\w+)=(\S+)", text))


def guest_swap(gdir):
    if gdir is None:
        return None
    off = next(float(p[1]) for p in (x.split() for x in (gdir / "offsets.txt").read_text().splitlines()) if p[0] == GROWER)
    rows = []
    for line in (gdir / (GROWER + ".log")).read_text().splitlines():
        p = line.split()
        if len(p) >= 11 and not p[0].startswith("#"):
            rows.append((float(p[0]) - off, int(p[5]) - int(p[6])))
    return rows


def load(d):
    marks = {m[1]: (float(m[2]), float(m[3]), m[4]) for m in map(MRE.match, (d / "scen.log").read_text(errors="replace").splitlines()) if m}
    names = {p[0]: p[1] for p in (x.split() for x in (d / "pre-xl-list.txt").read_text().splitlines()[1:]) if len(p) > 1}
    g = names[GROWER]
    ev = {"target": [], "meminfo": []}
    alloc = []
    for line in (d / "rec.txt").read_text().splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "E" and len(p) > 3 and p[3].isdigit():
            m = re.match(r"^/local/domain/(\d+)/memory/(target|meminfo)$", p[2])
            if m and m[1] == g:
                ev[m[2]].append((float(p[1]), int(p[3]) * 1024))
        elif p[0] == "S":
            for x in p[2:]:
                k, v = x.split("=")
                if k == g:
                    alloc.append((float(p[1]), int(v) * 1024))
    balances, cur = [], {}
    for m in map(JRE.match, (d / "journal-unit.txt").read_text(errors="replace").splitlines()):
        if not m:
            continue
        s = STAT_DOM.match(m[5])
        if s:
            cur[s[1]] = (int(s[2]), int(s[3]), int(s[4]))
            continue
        s = STAT_XF.match(m[5])
        if s:
            balances.append((float(m[1]), cur, {a: int(b) for a, b in REQ.findall(s[2])}))
            cur = {}
    return marks, g, ev, alloc, balances


def classify(arm, lift, prev, g, raise_t):
    act, pref, last_target = lift[1][g]
    new = lift[2][g]
    flags = []
    if last_target < pref and new - last_target > 15 * MIB:
        flags.append("urgent")
    if prev is not None and lift[0] - prev[0] >= 4.98:
        flags.append("timer")
    if prev is not None and prev[0] < raise_t and new - 1 >= CAP:
        flags.append("raised-max")
    base = prev[1].get(g) if prev is not None else None
    if base is not None and min(pref / 1.3, MAXMEM_NEW) - min(base[1] / 1.3, MAXMEM_NEW) > 300 * MIB:
        flags.append("bypass")
    if arm == "stock":
        return "every report (stock)", flags
    order = ("urgent", "timer", "raised-max", "bypass") if arm == "fix" else ("urgent", "timer", "bypass")
    return next((f for f in order if f in flags), "other"), flags


def start_state(marks, i, swap_rows):
    used_kib = kv(marks["pre_%d" % i][2]).get("used_kib", "None")
    used = int(used_kib) / 1024 if used_kib.isdigit() else None
    st = kv(marks["start_state_%d" % i][2]) if "start_state_%d" % i in marks else None
    if st is not None:
        swap = int(st["swap_used_kB"]) / 1024 if st.get("swap_used_kB", "None").lstrip("-").isdigit() else None
        memavail = int(st["memavail_kB"]) / 1024 if st.get("memavail_kB", "None").isdigit() else None
        source = "start_state mark"
    else:
        raise_wall = marks["raise_%d" % i][1]
        before = [s for s in (swap_rows or []) if s[0] <= raise_wall]
        swap = before[-1][1] / 1024 if before else None
        mb = kv(marks["grow_end_%d" % i][2]).get("memavail_before_kB")
        memavail = int(mb) / 1024 if mb else None
        source = "guest sampler" if before else "none"
    headroom = 1500 - used if used is not None else None
    reasons = []
    if headroom is None:
        reasons.append("no reported use")
    elif not REF_HEADROOM_MIB[0] - TOL_MIB <= headroom <= REF_HEADROOM_MIB[1] + TOL_MIB:
        reasons.append("headroom %.0f MiB outside %d-%d" % (headroom, REF_HEADROOM_MIB[0] - TOL_MIB, REF_HEADROOM_MIB[1] + TOL_MIB))
    if swap is None:
        reasons.append("no swap record")
    elif swap > SWAP_MAX_MIB:
        reasons.append("swap %.0f MiB over %d" % (swap, SWAP_MAX_MIB))
    if "settle_timeout_%d" % i in marks or "settled_%d" % i not in marks:
        reasons.append("target not settled at the cap")
    return {"used_MiB": round(used) if used is not None else None, "swap_MiB": round(swap) if swap is not None else None,
            "memavail_MiB": round(memavail) if memavail is not None else None,
            "headroom_MiB": round(headroom) if headroom is not None else None, "source": source,
            "valid": not reasons, "invalid_reasons": reasons}


def analyse(d, swap_rows):
    marks, g, ev, alloc, balances = load(d)
    arm = d.name.split("-")[-1]
    s3 = json.loads((d / "s3-summary.json").read_text())
    tkeys = [t for t, _ in ev["target"]]
    ukeys = [t for t, _ in ev["meminfo"]]
    mode = kv(marks["act_start"][2]).get("mode", "start")
    reps = []
    i = 1
    while "grow_begin_%d" % i in marks:
        a = marks["grow_begin_%d" % i][0]
        end = marks["grow_end_%d" % i][0] + 10
        raise_t = marks["raise_%d" % i][0]
        ge = kv(marks["grow_end_%d" % i][2])
        r = {"run": d.name, "arm": arm, "mode": mode, "i": i, "start": start_state(marks, i, swap_rows)}
        if "swapreset_%d" % i in marks:
            sr = kv(marks["swapreset_%d" % i][2])
            r["swap_reset"] = {k: sr.get(k) for k in ("swap_used_before_kB", "swap_used_after_kB", "reset_s", "reset_rc", "qvm_run_rc")}
        lift_k = next((k for k, b in enumerate(balances) if b[0] >= raise_t and b[2].get(g, 0) > CAP), None)
        if lift_k is not None:
            lift = balances[lift_k]
            prev = balances[lift_k - 1] if lift_k > 0 else None
            path, flags = classify(arm, lift, prev, g, raise_t)
            r.update({"lift_delay_s": round(lift[0] - raise_t, 3), "lift_path": path, "lift_flags": flags,
                      "lift_request_MiB": round(lift[2][g] / MIB)})
        w = next(((t, v) for t, v in ev["target"] if t >= raise_t and v + 16 * MIB > CAP), None)
        r["write_delay_s"] = round(w[0] - raise_t, 3) if w else None
        peak = max([v for t, v in ev["meminfo"] if a <= t < end] or [0])
        r["peak_used_MiB"] = round(peak / MIB)
        acov = next((t for t, v in alloc if a <= t < end and v >= peak), None)
        r["alloc_cover_s"] = round(acov - a, 3) if acov else None
        pts = sorted(set([a, end] + [t for t in tkeys + ukeys if a < t < end]))
        below = 0.0
        for x, y in zip(pts, pts[1:]):
            j, k = bisect.bisect_right(tkeys, x) - 1, bisect.bisect_right(ukeys, x) - 1
            if j >= 0 and k >= 0 and ev["target"][j][1] < ev["meminfo"][k][1]:
                below += y - x
        r["target_below_use_s"] = round(below, 3)
        s3r = s3["repeats"][i - 1]
        gb = s3r["below_demand_by_qube"].get("g", [0, 0])
        r.update({"grower_below_s": gb[0], "grower_below_max_MiB": gb[1],
                  "others_below": {k: v for k, v in s3r["below_demand_by_qube"].items() if k != "g"},
                  "balances": s3r["balances"], "target_writes": s3r["target_writes"],
                  "warnings": len(s3r["warnings"]), "grower_pswpout_MiB": round(int(ge.get("pswpout", 0)) * 4 / 1024),
                  "grower_pswpin_MiB": round(int(ge.get("pswpin", 0)) * 4 / 1024), "oom_kill": int(ge.get("oom_kill", -1)),
                  "py_rc": ge.get("py_rc")})
        reps.append(r)
        i += 1
    return reps


def spread(vals):
    vals = [v for v in vals if v is not None]
    return "%s / %s / %s" % (round(min(vals), 3), round(statistics.median(vals), 3), round(max(vals), 3)) if vals else "-"


def exact_p(x, y):
    obs = abs(statistics.mean(x) - statistics.mean(y))
    pool = list(x) + list(y)
    n = len(pool)
    hits = total = 0
    for c in itertools.combinations(range(n), len(x)):
        cs = set(c)
        a = [pool[k] for k in c]
        b = [pool[k] for k in range(n) if k not in cs]
        total += 1
        if abs(statistics.mean(a) - statistics.mean(b)) >= obs - 1e-12:
            hits += 1
    return hits / total, total


def main():
    args = sys.argv[1:]
    count_all = "--all" in args
    args = [a for a in args if a != "--all"]
    k = args.index("--out")
    out = Path(args[k + 1])
    args = args[:k] + args[k + 2:]
    runs = Path(args[0])
    gdir = None if args[1] == "-" else Path(args[1])
    swap_rows = guest_swap(gdir)
    reps = []
    for name in args[2:]:
        reps += analyse(runs / name, swap_rows)
    print("== start states (counted: headroom below the old maximum %d-%d MiB, used swap <= %d MiB, settled at the cap%s)" % (
        REF_HEADROOM_MIB[0] - TOL_MIB, REF_HEADROOM_MIB[1] + TOL_MIB, SWAP_MAX_MIB, "; --all: every repeat counted" if count_all else ""))
    for r in reps:
        s = r["start"]
        sr = r.get("swap_reset", {})
        print("  %-16s r%d %-7s used %s swap %s memavail %s headroom %s (%s) %s | reset %s | lift %s s via %s | write %s s | below %s s max %s MiB | swap-out %s MiB" % (
            r["run"], r["i"], r["arm"], s["used_MiB"], s["swap_MiB"], s["memavail_MiB"], s["headroom_MiB"], s["source"],
            "valid" if s["valid"] else "INVALID: " + "; ".join(s["invalid_reasons"]),
            ("%s->%s kB in %s s rc %s" % (sr.get("swap_used_before_kB"), sr.get("swap_used_after_kB"), sr.get("reset_s"), sr.get("reset_rc"))) if sr else "-",
            r.get("lift_delay_s"), r.get("lift_path"), r["write_delay_s"], r["grower_below_s"], r["grower_below_max_MiB"], r["grower_pswpout_MiB"]))
    summary = {"rule": {"headroom_MiB": [REF_HEADROOM_MIB[0] - TOL_MIB, REF_HEADROOM_MIB[1] + TOL_MIB], "swap_max_MiB": SWAP_MAX_MIB,
                        "count_all": count_all}, "repeats": reps, "groups": {}}
    for mode in sorted({r["mode"] for r in reps}):
        sel = [r for r in reps if r["mode"] == mode]
        print("== mode %s" % mode)
        dropped = [r for r in sel if not r["start"]["valid"]]
        print("   repeats: %d, not counted: %d%s" % (len(sel), 0 if count_all else len(dropped), "" if count_all else " (%s)" % "; ".join(sorted({x for r in dropped for x in r["start"]["invalid_reasons"]}))))
        runmeans = {}
        for arm in ARMS:
            a = [r for r in sel if r["arm"] == arm]
            if not a:
                print("   %s: no runs" % arm)
                continue
            counted = [r for r in a if count_all or r["start"]["valid"]]
            per_run = {}
            for name in sorted({r["run"] for r in a}):
                c = [r for r in counted if r["run"] == name]
                if c:
                    per_run[name] = {m: statistics.mean(r[m] for r in c if r.get(m) is not None) for m in MEASURES}
                    per_run[name]["n"] = len(c)
            runmeans[arm] = per_run
            paths = {}
            for r in counted:
                paths[r.get("lift_path")] = paths.get(r.get("lift_path"), 0) + 1
            print("   %s: %d runs, %d repeats, %d counted, %d runs with counted repeats; path %s" % (
                arm, len({r["run"] for r in a}), len(a), len(counted), len(per_run), paths))
            for m in MEASURES:
                print("      %-22s repeats %-28s run means %s" % (m, spread([r.get(m) for r in counted]), spread([v[m] for v in per_run.values()])))
            print("      %-22s %s" % ("repeats below use", "%d of %d" % (sum(1 for r in counted if r["grower_below_s"] > 0), len(counted))))
            summary["groups"]["%s/%s" % (mode, arm)] = {"runs": per_run, "paths": paths, "repeats": len(a), "counted": len(counted)}
        for x, y in itertools.combinations([arm for arm in ARMS if arm in runmeans], 2):
            if len(runmeans[x]) < 2 or len(runmeans[y]) < 2:
                print("   %s vs %s: not enough runs with counted repeats (%d and %d)" % (x, y, len(runmeans[x]), len(runmeans[y])))
                continue
            for m in MEASURES:
                xs = [v[m] for v in runmeans[x].values()]
                ys = [v[m] for v in runmeans[y].values()]
                p, n = exact_p(xs, ys)
                print("   %s vs %s, %-22s run means %.3f against %.3f, exact permutation p = %.3f (%d splits)" % (
                    x, y, m, statistics.mean(xs), statistics.mean(ys), p, n))
                summary["groups"].setdefault("tests", []).append({"mode": mode, "pair": [x, y], "measure": m, "p": p, "splits": n})
    out.mkdir(parents=True, exist_ok=True)
    (out / "s3r-summary.json").write_text(json.dumps(summary, indent=1) + "\n")


if __name__ == "__main__":
    main()
