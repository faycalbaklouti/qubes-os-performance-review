#!/usr/bin/env python3
"""perf2bm: how long memory reports waited before the daemon handled them (review round 2).

INFO runs (one daemon, no domain created or destroyed): every handled meminfo event logs one
balance_when_*() line, and events are handled in the order xenstored delivered them, so the
n-th such line is the (n - offset)-th meminfo write the recorder saw. The offset is the one
under which every change in the daemon's view between two applied balances (its stat: lines)
comes from a domain whose events were handled in between.
DEBUG runs: per qube, the meminfo_changed() lines after its add_domain() line are, in order,
the event the new watch fires at once and then one event per write.
A report still queued when the journal was saved has no handling time and is left out, so the
waits are lower bounds.
Usage: backlog.py RUNSDIR
"""
import datetime
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+) ?(.*)$")
STAT = re.compile(r"^stat: dom '(\d+)' act=(-?\d+) pref=(-?\d+) last_target=(-?\d+)")
DOMID = re.compile(r"domid='?(\d+)'?")


def pct(v, p):
    v = sorted(v)
    k = (len(v) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


def stats(v):
    if not v:
        return "n=0"
    return "n=%d median %.3f p90 %.3f max %.3f; over 1 s: %d" % (
        len(v), statistics.median(v), pct(v, 90), max(v), sum(1 for x in v if x > 1))


def journal(d):
    return [(float(m[1]), m[3].strip(), m[5]) for m in map(
        JRE.match, (d / "journal-unit.txt").read_text(errors="replace").splitlines()) if m]


def meminfo_writes(d, digits_only):
    out = []
    for line in (d / "rec.txt").read_text().splitlines():
        p = line.split()
        if len(p) >= 3 and p[0] == "E":
            m = re.match(r"^/local/domain/(\d+)/memory/meminfo$", p[2])
            if m:
                v = p[3] if len(p) > 3 else ""
                if v.isdigit() or not digits_only:
                    out.append((float(p[1]), m[1], v))
    return out


def marks(d):
    return {m[1]: float(m[2]) for m in map(MRE.match, (d / "scen.log").read_text(errors="replace").splitlines()) if m}


def t0t1(d):
    v = dict(re.findall(r"^(T0|T1) mono=([\d.]+)", (d / "driver.log").read_text(), re.M))
    return float(v["T0"]), float(v["T1"])


def starts(jl):
    return [t for t, _, m in jl if m.startswith("MIN_PREFMEM=")]


def handled_info(jl):
    comp, applied, cur = [], [], None
    for t, _, msg in jl:
        if msg.startswith("balance_when_"):
            comp.append(t)
            cur = None
        elif msg.startswith("stat: dom "):
            m = STAT.match(msg)
            if cur is None:
                cur = {"h": len(comp) - 1, "prefs": {}, "t": t, "end": t}
                applied.append(cur)
            cur["prefs"][m[1]] = int(m[3])
        elif msg.startswith("stat: xenfree=") and cur is not None:
            cur["t"] = cur["end"] = t
        elif msg.startswith("mem-set domain") and cur is not None:
            cur["end"] = t
        elif msg.startswith("do_balloon"):
            cur = None
    return comp, applied


def fifo_offset(arr, applied, lo=-5, hi=90):
    scores = []
    for off in range(lo, hi):
        viol = ok = 0
        for p, a in zip(applied, applied[1:]):
            i0, i1 = p["h"] + 1 - off, a["h"] - off
            if i0 < 0 or i1 >= len(arr):
                continue
            changed = {k for k, v in a["prefs"].items() if k in p["prefs"] and p["prefs"][k] != v}
            if changed:
                if changed <= {arr[i][1] for i in range(i0, i1 + 1)}:
                    ok += 1
                else:
                    viol += 1
        scores.append((viol, -ok, off))
    scores.sort()
    return scores[0][2], [(s[2], s[0]) for s in scores[:3]]


def info_waits(d, a, b, label):
    jl = journal(d)
    st = starts(jl)
    comp, applied = handled_info(jl)
    arr = [x for x in meminfo_writes(d, True) if x[0] >= st[0]]
    off, top = fifo_offset(arr, applied)
    waits = {}
    for i, (t, dom, v) in enumerate(arr):
        j = i + off
        if 0 <= j < len(comp):
            waits[i] = comp[j] - t
    neg = sum(1 for w in waits.values() if w < -0.004)
    inwin = [i for i, x in enumerate(arr) if a <= x[0] < b]
    w_in = [waits[i] for i in inwin if i in waits]
    queued_t1 = sum(1 for i, x in enumerate(arr) if x[0] < b and (i not in waits or comp[i + off] >= b))
    ends = {ap["h"]: ap["end"] for ap in applied}
    idle = 0.0
    for n in range(1, len(comp)):
        lo_, hi_ = max(ends.get(n - 1, comp[n - 1]), a), min(comp[n], b)
        if hi_ - lo_ > 0.02:
            idle += hi_ - lo_
    print("%-13s offset %d (best 3 offset/violations %s); negative waits %d | written %d, handled %d, still queued at the end %d,"
          " handled after the journal ends %d | wait %s | idle %.1f s of %.1f s" % (
              label, off, top, neg, len(inwin), sum(1 for t in comp if a <= t < b), queued_t1,
              len(inwin) - len(w_in), stats(w_in), idle, b - a))
    return arr, waits, comp, applied


def debug_waits(d, a, b):
    jl = journal(d)
    st = starts(jl) + [float("inf")]
    wr = meminfo_writes(d, False)
    res = []
    for s0, s1 in zip(st, st[1:]):
        reg, ev = {}, defaultdict(list)
        for t, _, msg in jl:
            if s0 <= t < s1:
                if msg.startswith("add_domain("):
                    reg.setdefault(DOMID.search(msg)[1], t)
                elif msg.startswith("meminfo_changed("):
                    ev[DOMID.search(msg)[1]].append(t)
        for dom, t_reg in reg.items():
            e = [t for t in ev[dom] if t >= t_reg]
            w = [(t, v) for t, dd, v in wr if dd == dom and t_reg - 0.05 <= t < s1]
            for s in range(-2, 4):
                pairs = [(w[k], e[1 + k + s]) for k in range(len(w)) if 0 <= 1 + k + s < len(e)]
                if pairs and min(te - tw for (tw, _), te in pairs) >= -0.004:
                    res += [(tw, dom, te - tw, v) for (tw, v), te in pairs]
                    break
    return [(t, dom, x) for t, dom, x, v in res if v.isdigit() and a <= t <= b]


def requests(jl):
    out = []
    for i, (t, _, msg) in enumerate(jl):
        if msg.startswith("do_balloon(") or msg.startswith("do_balloon_dom("):
            end = next((t2 for t2, _, m2 in jl[i:] if m2.startswith("client disconnected")), None)
            if end is not None:
                out.append((t, end))
    return out


def applied_durations(jl, a, b):
    durs, cur = [], None
    for t, _, msg in jl:
        if msg.startswith("stat: xenfree="):
            cur = [t, t]
            if a <= t < b:
                durs.append(cur)
        elif msg.startswith("mem-set domain") and cur is not None:
            cur[1] = t
        elif msg.startswith("balance_when_") or msg.startswith("do_balloon"):
            cur = None
    return [e - s for s, e in durs]


def utc(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def ticks_per_s(gdir, wa, wb):
    offs = dict((p[0], float(p[1])) for p in (l.split() for l in (gdir / "offsets.txt").read_text().splitlines()) if len(p) >= 2)
    tot = 0.0
    for q, off in offs.items():
        rows = []
        for line in (gdir / (q + ".log")).read_text().splitlines():
            p = line.split()
            if len(p) >= 11 and not p[0].startswith("#"):
                w = float(p[0]) - off
                if wa <= w < wb:
                    rows.append((w, int(p[10])))
        if len(rows) >= 2 and rows[-1][1] >= rows[0][1]:
            tot += (rows[-1][1] - rows[0][1]) / (rows[-1][0] - rows[0][0])
    return tot


def main():
    runs = Path(sys.argv[1])
    print("## 1. stock core windows (INFO), reports written in [T0, T1)")
    for n in ("s1w1-stock", "s1w3-stock", "s2w1-stock", "s2w3-stock"):
        info_waits(runs / n, *t0t1(runs / n), n)
    print("## 2. patched core windows (INFO): idle time only (the timer adds handled lines, no FIFO match)")
    for n in ("s1w2-patched", "s2w2-patched"):
        a, b = t0t1(runs / n)
        comp, applied = handled_info(journal(runs / n))
        ends = {ap["h"]: ap["end"] for ap in applied}
        idle = sum(max(0.0, min(comp[k], b) - max(ends.get(k - 1, comp[k - 1]), a)) for k in range(1, len(comp))
                   if min(comp[k], b) - max(ends.get(k - 1, comp[k - 1]), a) > 0.02)
        print("%-13s idle %.1f s of %.1f s (%.1f%%)" % (n, idle, b - a, 100 * idle / (b - a)))
    print("## 3. scenario 5 (DEBUG), per qube, reports written in [armed, action_end]")
    for n in ("s5-stock", "s5-patched"):
        d = runs / n
        mk = marks(d)
        res = debug_waits(d, mk["armed"], mk["action_end"])
        w = [x for _, _, x in res]
        req = requests(journal(d))
        slow = [(t, t + x) for t, _, x in res if x > 1]
        behind = sum(1 for tw, th in slow if any(r0 < th and r1 > tw for r0, r1 in req))
        print("%-11s wait %s; over 3 s: %d; over 1 s while a memory request held the lock: %d of %d" % (
            n, stats(w), sum(1 for x in w if x > 3), behind, len(slow)))
    print("## 4. scenario 2 stock (INFO), reports written during each grow-and-hold")
    d = runs / "s2-stock"
    mk = marks(d)
    arr, waits, comp, applied = info_waits(d, mk["armed"], mk["action_end"], "s2-stock")
    names = dict((p[1], p[0]) for p in (l.split() for l in (d / "pre-xl-list.txt").read_text().splitlines()[1:]) if len(p) > 1)
    for k in range(1, 7):
        g0, g1 = mk["grow_begin_%d" % k], mk["grow_end_%d" % k]
        al = [waits[i] for i, x in enumerate(arr) if g0 <= x[0] <= g1 and i in waits]
        i1 = [waits[i] for i, x in enumerate(arr) if g0 <= x[0] <= g1 and i in waits and names.get(x[1]) == "perf2bm-qm-i1"]
        print("  repeat %d: all reports %s | i1's reports: min %.2f median %.2f max %.2f" % (
            k, stats(al), min(i1), statistics.median(i1), max(i1)))
    print("## 5. stock daemon at DEBUG and INFO: applied balances per minute, time per applied balance, CPU")
    for n, lvl in (("s9-stock", "DEBUG"), ("s5-stock", "DEBUG"), ("s7-stock", "INFO"), ("s2-stock", "INFO"),
                   ("s1w1-stock", "INFO"), ("s1w3-stock", "INFO"), ("s2w1-stock", "INFO"), ("s2w3-stock", "INFO")):
        d = runs / n
        jl = journal(d)
        spans = []
        if n == "s9-stock":
            mk = marks(d)
            consumed = re.search(r"perf2bm-qmd-s9-stock\.service: Consumed ([\d.]+)s CPU time", (d / "journal-all.txt").read_text())
            cpu2 = int(re.search(r"CPUUsageNSec=(\d+)", (d / "scen.log").read_text().split("MARK action_end", 1)[1])[1]) / 1e9
            spans = [("before restart", mk["armed"] + 10, mk["restart_begin"], float(consumed[1]) / (mk["restart_begin"] - mk["armed"])),
                     ("after restart", mk["restart_end"], mk["obs_end"], cpu2 / (mk["action_end"] - mk["restart_end"]))]
        else:
            if (d / "scen.log").exists():
                mk = marks(d)
                cpu = int(re.search(r"CPUUsageNSec=(\d+)", (d / "scen.log").read_text().split("MARK action_end", 1)[1])[1]) / 1e9
                spans = [("run", mk["armed"] + 20, mk["action_end"], cpu / (mk["action_end"] - mk["armed"]))]
            else:
                a, b = t0t1(d)
                ns = [int(x) for x in re.findall(r"CPUUsageNSec=(\d+)", (d / "driver.log").read_text())]
                spans = [("window", a, b, (ns[1] - ns[0]) / 1e9 / (b - a))]
        for lab, a, b, cpu in spans:
            nb = sum(1 for t, _, m in jl if a <= t < b and m.startswith("stat: xenfree="))
            du = applied_durations(jl, a, b)
            print("  %-10s %-5s %-14s %.1f s: %.1f applied balances per minute, time per applied balance median %.3f s, CPU %.1f%%" % (
                n, lvl, lab, b - a, nb * 60 / (b - a), statistics.median(du), 100 * cpu))
    print("## 6. guest xen-balloon CPU ticks per second, all 10 qubes (runs/guest-phaseB, clock offsets applied)")
    g = runs / "guest-phaseB"
    periods = [("stock service, WARNING, churn: between series 1 and 2", "2026-12-10T12:02:26Z", "2026-12-10T12:02:43Z"),
               ("stock service, WARNING, churn: after series 2, before prep", "2026-12-10T12:16:20Z", "2026-12-10T12:16:40Z"),
               ("stock service, WARNING, churn: after prep, before phase A", "2026-12-10T12:18:26Z", "2026-12-10T12:19:23Z")]
    for n in ("s1w1-stock", "s1w2-patched", "s1w3-stock", "s2w1-stock", "s2w2-patched", "s2w3-stock"):
        v = dict(re.findall(r"^(T0|T1) mono=[\d.]+ .* wall=([\d.]+)", (runs / n / "driver.log").read_text(), re.M))
        periods.append(("%s INFO window" % n, float(v["T0"]), float(v["T1"])))
    for lab, a, b in periods:
        wa, wb = (utc(a), utc(b)) if isinstance(a, str) else (a, b)
        print("  %-58s %5.1f s: %6.1f ticks/s" % (lab, wb - wa, ticks_per_s(g, wa, wb)))


main()
