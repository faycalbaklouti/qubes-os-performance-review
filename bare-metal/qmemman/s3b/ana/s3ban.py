#!/usr/bin/env python3
"""perf2bm scenario 3b: per growth repeat, how the raise of the grower's maximum memory (a dom0 write of its xenstore
memory/hotplug-max, made by act_s3b.py) reached its memory target, and how far the grower fell behind its use.

Reads each run's scen.log (MARK lines of act_s3b.py), rec.txt (rec2.py: xenstore events, allocation samples every
0.1 s), journal-unit.txt (the daemon at INFO: the stat: lines that print_stats() writes for every applied balance)
and s3-summary.json (kit2/s3an.py, run it first: below-demand time, balances and target writes per repeat).

Per repeat:
- raise_to_ack_ms: from the start of the hotplug-max write to the grower's "started" line, an upper bound for the
  gap between the write and the start of the growth (mode start);
- since_prev_balance_s: time from the last applied balance to the raise (the PR postpones surplus balances for 5 s);
- lift: the first applied balance after the raise whose request sets the grower above its 1500 MiB cap; its delay
  from the raise, the grower's used memory the daemon had then (pref / 1.3) and its growth since the raise, and the
  code path that let it through, checked in the order of the PR's do_balance():
    urgent  the grower was below its preferred memory (last_target < pref and the change > 15 MiB);
    timer   5 s or more after the previous applied balance (the PR's timer, or a report after the due time);
    bypass  the grower's used memory grew by more than 300 MiB since the previous applied balance;
    other   none of these (with the stock daemon every significant balance runs at once);
- write_delay_s: from the raise to the recorder's first grower target write above the cap;
- target_below_use_s: time in the window during which the grower's memory/target (the allocation its balloon driver
  aims for; Xen's allocation settles at this value) was below the used memory it last reported; cover_s: from the
  growth start until memory/target first reached the repeat's peak use;
- alloc_cover_s: from the growth start until Xen's allocation of the grower first reached that peak.
Usage: s3ban.py RUNSDIR RUN...   (writes RUN/s3b-summary.json; prints one block per run and spreads per mode and arm)
"""
import bisect
import json
import re
import statistics
import sys
from pathlib import Path

GROWER = "perf2bm-qm-g"
CAP = 1500 * 1024 * 1024
MAXMEM_NEW = 8000 * 1024 * 1024
MIB = 1024 * 1024
JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+) ?(.*)$")
STAT_DOM = re.compile(r"^stat: dom '(\d+)' act=(\d+) pref=(\d+) last_target=(\d+)")
STAT_XF = re.compile(r"^stat: xenfree=(-?\d+) memset_reqs=(.*)$")
REQ = re.compile(r"\('(\d+)', (\d+)\)")


def kv(text):
    return dict(re.findall(r"(\w+)=(\S+)", text))


class LastWrittenValue:
    def __init__(self, series):
        self.t = [x for x, _ in series]
        self.v = [y for _, y in series]

    def at(self, t):
        j = bisect.bisect_right(self.t, t) - 1
        return self.v[j] if j >= 0 else None

    def times(self, a, b):
        return [x for x in self.t if a < x < b]


def load(d):
    marks = {}
    for m in map(MRE.match, (d / "scen.log").read_text(errors="replace").splitlines()):
        if m:
            marks[m[1]] = (float(m[2]), m[4])
    names = {p[0]: p[1] for p in (x.split() for x in (d / "pre-xl-list.txt").read_text().splitlines()[1:]) if len(p) > 1}
    g = names[GROWER]
    ev = {"target": [], "meminfo": [], "hotplug-max": []}
    alloc = []
    for line in (d / "rec.txt").read_text().splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "E" and len(p) > 3 and p[3].isdigit():
            m = re.match(r"^/local/domain/(\d+)/memory/(target|meminfo|hotplug-max)$", p[2])
            if m and m[1] == g:
                ev[m[2]].append((float(p[1]), int(p[3]) * 1024))
        elif p[0] == "S":
            for x in p[2:]:
                k, v = x.split("=")
                if k == g:
                    alloc.append((float(p[1]), int(v) * 1024))
    balances = []
    cur = {}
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


def used_from_pref(pref):
    # pref_mem() = max(min(used * 1.3, maxmem), 200 MiB); only an unclamped pref gives the used memory back
    return pref / 1.3


def classify(arm, lift, prev, g):
    act, pref, last_target = lift[1][g]
    new = lift[2][g]
    flags = []
    if last_target < pref and new - last_target > 15 * MIB:
        flags.append("urgent")
    if prev is not None and lift[0] - prev[0] >= 4.98:
        flags.append("timer")
    base = prev[1].get(g) if prev is not None else None
    growth = None
    if base is not None:
        growth = min(used_from_pref(pref), MAXMEM_NEW) - min(used_from_pref(base[1]), MAXMEM_NEW)
        if growth > 300 * MIB:
            flags.append("bypass")
    if arm == "patched":
        path = flags[0] if flags else "other"
    else:
        path = "every report (stock)"
    return path, flags, growth


def analyse(d):
    marks, g, ev, alloc, balances = load(d)
    arm = d.name.split("-")[-1]
    s3 = json.loads((d / "s3-summary.json").read_text())
    target, used = LastWrittenValue(ev["target"]), LastWrittenValue(ev["meminfo"])
    mode = kv(marks["act_start"][1]).get("mode", "start")
    reps = []
    i = 1
    while "grow_begin_%d" % i in marks:
        a = marks["grow_begin_%d" % i][0]
        end = marks["grow_end_%d" % i][0] + 10
        raise_t = marks["raise_%d" % i][0]
        rk, st, pre = kv(marks["raise_%d" % i][1]), kv(marks["started_%d" % i][1]), kv(marks["pre_%d" % i][1])
        ge = kv(marks["grow_end_%d" % i][1])
        used0 = int(pre["used_kib"]) * 1024
        rec_raise = next((t for t, v in ev["hotplug-max"] if t >= raise_t - 0.01 and v == MAXMEM_NEW), None)
        before = [b for b in balances if b[0] < raise_t]
        lift_k = next((k for k, b in enumerate(balances) if b[0] >= raise_t and b[2].get(g, 0) > CAP), None)
        r = {"i": i, "mode": mode,
             "pre_used_MiB": round(used0 / MIB), "pre_target_MiB": round((int(pre["target_kib"]) + 16384) / 1024),
             "pre_alloc_MiB": round(int(pre["mem_kb"]) / 1024),
             "settle_waited_s": float(kv(marks.get("settled_%d" % i, (0, "waited_s=nan"))[1]).get("waited_s", "nan")),
             "raise_write_ms": round((float(rk["write_end_mono"]) - raise_t) * 1000, 2),
             "raise_seen_by_recorder_ms": round((rec_raise - raise_t) * 1000, 2) if rec_raise else None,
             "since_prev_balance_s": round(raise_t - before[-1][0], 2) if before else None}
        if mode == "start":
            r["raise_to_ack_ms"] = round(float(st["raise_to_ack_s"]) * 1000, 2)
            r["go_to_ack_ms"] = round(float(st["go_to_ack_s"]) * 1000, 2)
        else:
            r["raise_after_go_s"] = float(rk["since_go_s"])
            r["raise_trigger_used_MiB"] = round(int(rk["trigger_used_kib"]) / 1024) if rk.get("trigger_used_kib", "None").isdigit() else None
        if lift_k is not None:
            lift = balances[lift_k]
            prev = balances[lift_k - 1] if lift_k > 0 else None
            path, flags, growth = classify(arm, lift, prev, g)
            act, pref, last_target = lift[1][g]
            used_at_lift = max(used.at(lift[0]) or 0, used0)
            r.update({"lift_delay_s": round(lift[0] - raise_t, 3), "lift_path": path, "lift_flags": flags,
                      "lift_new_target_MiB": round(lift[2][g] / MIB), "lift_old_target_MiB": round(last_target / MIB),
                      "lift_used_seen_MiB": round(used_from_pref(pref) / MIB),
                      "lift_growth_since_prev_balance_MiB": round(growth / MIB) if growth is not None else None,
                      "lift_used_reported_MiB": round(used_at_lift / MIB),
                      "lift_growth_since_pre_MiB": round((used_at_lift - used0) / MIB),
                      "lift_prev_balance_gap_s": round(lift[0] - prev[0], 3) if prev else None,
                      "balances_raise_to_lift": sum(1 for b in balances if raise_t <= b[0] < lift[0])})
        w = next(((t, v) for t, v in ev["target"] if t >= raise_t and v + 16 * MIB > CAP), None)
        r["write_delay_s"] = round(w[0] - raise_t, 3) if w else None
        peak = max([v for t, v in ev["meminfo"] if a <= t < end] or [0])
        r["peak_used_MiB"] = round(peak / MIB)
        r["peak_alloc_MiB"] = round(max([v for t, v in alloc if a <= t < end] or [0]) / MIB)
        cover = next((t for t, v in ev["target"] if a <= t < end and v >= peak), None)
        r["cover_s"] = round(cover - a, 3) if cover else None
        acov = next((t for t, v in alloc if a <= t < end and v >= peak), None)
        r["alloc_cover_s"] = round(acov - a, 3) if acov else None
        pts = sorted(set([a, end] + [t for t in target.t + used.t if a < t < end]))
        below = 0.0
        for x, y in zip(pts, pts[1:]):
            tv, uv = target.at(x), used.at(x)
            if tv is not None and uv is not None and tv < uv:
                below += y - x
        r["target_below_use_s"] = round(below, 3)
        s3r = s3["repeats"][i - 1]
        gb = s3r["below_demand_by_qube"].get("g", [0, 0])
        r.update({"below_demand_qube_s": s3r["below_demand_qube_s"], "below_demand_max_MiB": s3r["below_demand_max_MiB"],
                  "grower_below_s": gb[0], "grower_below_max_MiB": gb[1],
                  "others_below": {k: v for k, v in s3r["below_demand_by_qube"].items() if k != "g"},
                  "balances": s3r["balances"], "target_writes": s3r["target_writes"],
                  "low_mem_lines": s3r["low_mem_lines"], "warnings": len(s3r["warnings"]),
                  "grower_pswpin_MiB": round(int(ge.get("pswpin", 0)) * 4 / 1024),
                  "grower_pswpout_MiB": round(int(ge.get("pswpout", 0)) * 4 / 1024),
                  "grower_oom_kill": int(ge.get("oom_kill", -1)), "alloc_3GiB_s": float(ge.get("alloc_3GiB_s", "nan")),
                  "memtotal_ramp_end_MiB": round(int(ge.get("memtotal_ramp_end_kB", 0)) / 1024),
                  "py_rc": ge.get("py_rc"), "qvm_run_rc": ge.get("qvm_run_rc")})
        reps.append(r)
        i += 1
    out = {"run": d.name, "arm": arm, "mode": mode, "repeats": reps}
    (d / "s3b-summary.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


def spread(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return "-"
    return "%s / %s / %s" % (min(vals), round(statistics.median(vals), 3), max(vals))


def main():
    runs = Path(sys.argv[1])
    pooled = {}
    for name in sys.argv[2:]:
        s = analyse(runs / name)
        print("== %s (%s, mode %s)" % (name, s["arm"], s["mode"]))
        for r in s["repeats"]:
            print("  repeat %d: pre used %s MiB target %s alloc %s | raise->ack %s ms, since prev balance %s s | lift %s s"
                  " via %s %s (used seen %s MiB, +%s since prev balance, reported +%s since pre) -> %s MiB | write %s s"
                  " | target<use %.2f s, cover %s s, alloc cover %s s | grower below %.2f s max %s MiB | swap out %s MiB in %s"
                  " | balances %s writes %s | peak used %s alloc %s MemTotal %s" % (
                      r["i"], r["pre_used_MiB"], r["pre_target_MiB"], r["pre_alloc_MiB"],
                      r.get("raise_to_ack_ms", "-"), r["since_prev_balance_s"], r.get("lift_delay_s"), r.get("lift_path"),
                      r.get("lift_flags"), r.get("lift_used_seen_MiB"), r.get("lift_growth_since_prev_balance_MiB"),
                      r.get("lift_growth_since_pre_MiB"), r.get("lift_new_target_MiB"), r["write_delay_s"],
                      r["target_below_use_s"], r["cover_s"], r["alloc_cover_s"], r["grower_below_s"],
                      r["grower_below_max_MiB"], r["grower_pswpout_MiB"], r["grower_pswpin_MiB"], r["balances"],
                      r["target_writes"], r["peak_used_MiB"], r["peak_alloc_MiB"], r["memtotal_ramp_end_MiB"]))
            if r["others_below"]:
                print("     others below demand: %s" % r["others_below"])
        pooled.setdefault((s["mode"], s["arm"]), []).extend(s["repeats"])
    keys = ["raise_to_ack_ms", "since_prev_balance_s", "lift_delay_s", "lift_growth_since_pre_MiB", "write_delay_s",
            "target_below_use_s", "cover_s", "alloc_cover_s", "grower_below_s", "grower_below_max_MiB",
            "below_demand_qube_s", "below_demand_max_MiB", "grower_pswpout_MiB", "grower_pswpin_MiB", "balances",
            "target_writes", "peak_used_MiB", "peak_alloc_MiB", "memtotal_ramp_end_MiB", "alloc_3GiB_s",
            "raise_after_go_s", "raise_trigger_used_MiB"]
    for (mode, arm), reps in sorted(pooled.items()):
        print("== pooled mode %s, %s: %d repeats (min / median / max)" % (mode, arm, len(reps)))
        paths = {}
        for r in reps:
            paths[r.get("lift_path")] = paths.get(r.get("lift_path"), 0) + 1
        print("   lift path: %s" % paths)
        for k in keys:
            print("   %-28s %s" % (k, spread([r.get(k) for r in reps])))
        print("   %-28s %.2f" % ("grower_below_s total", sum(r["grower_below_s"] for r in reps)))
        print("   %-28s %.2f" % ("below_demand_qube_s total", sum(r["below_demand_qube_s"] for r in reps)))
        print("   %-28s %d" % ("grower_pswpout_MiB total", sum(r["grower_pswpout_MiB"] for r in reps)))
        print("   %-28s %d of %d" % ("repeats with grower below", sum(1 for r in reps if r["grower_below_s"] > 0), len(reps)))


main()
