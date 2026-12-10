#!/usr/bin/env python3
"""perf2bm: how late each daemon processes meminfo reports (DEBUG runs) and when a new qube gets its first target.
Reports processed in the first 3 s after a daemon start/restart are skipped (initial watch events re-read old values),
and so are reports processed after action_end, when the recorder had stopped and a value could only be matched to an
older write of the same number.
lag = time of the daemon's refresh_meminfo(domid=N, b'V') line minus the recorder's xenstore event that wrote V.
Usage: lag.py RUNDIR...   (prints one block per run)"""
import re
import statistics
import sys
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
RRE = re.compile(r"^refresh_meminfo\(domid=(\d+), untrusted_meminfo_key=b'(\d+)'\)")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=[\d.]+ ?(.*)$")


def pct(v, p):
    v = sorted(v)
    k = (len(v) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


for d in map(Path, sys.argv[1:]):
    ev = {}
    tgt = {}
    for line in (d / "rec.txt").read_text().splitlines():
        p = line.split()
        if len(p) > 3 and p[0] == "E":
            m = re.match(r"^/local/domain/(\d+)/memory/(meminfo|target)$", p[2])
            if m and p[3].isdigit():
                (ev if m[2] == "meminfo" else tgt).setdefault(m[1], []).append((float(p[1]), p[3]))
    marks = {}
    for line in (d / "scen.log").read_text(errors="replace").splitlines():
        m = MRE.match(line)
        if m:
            marks[m[1]] = (float(m[2]), m[3])
    end = marks["action_end"][0]
    lags = []
    waits = []
    starts = []
    for line in (d / "journal-all.txt").read_text(errors="replace").splitlines():
        m = JRE.match(line)
        if m and m[3].strip() == "systemd" and m[5].startswith("Started perf2bm-qmd-"):
            starts.append(float(m[1]))
    for line in (d / "journal-unit.txt").read_text(errors="replace").splitlines():
        m = JRE.match(line)
        if not m:
            continue
        r = RRE.match(m[5])
        if not r:
            continue
        t = float(m[1])
        if t > end or any(s <= t < s + 3 for s in starts):
            continue
        cands = [te for te, v in ev.get(r[1], []) if v == r[2] and te <= t + 0.002]
        if cands:
            lags.append(t - max(cands))
            waits.append((max(cands), t))
    print("=====", d.name, "processed reports %d" % len(lags))
    if lags:
        print("  lag s: median %.3f p90 %.3f p99 %.3f max %.3f; over 1 s: %d; over 3 s: %d" % (
            statistics.median(lags), pct(lags, 90), pct(lags, 99), max(lags), sum(1 for x in lags if x > 1), sum(1 for x in lags if x > 3)))
        jl = [(float(m[1]), m[5]) for m in map(JRE.match, (d / "journal-unit.txt").read_text(errors="replace").splitlines()) if m]
        req = []
        for i, (t0, msg) in enumerate(jl):
            if msg.startswith("do_balloon(") or msg.startswith("do_balloon_dom("):
                t1 = next((t for t, m2 in jl[i:] if m2.startswith("client disconnected")), None)
                if t1 is not None:
                    req.append((t0, t1))
        slow = [(te, t) for te, t in waits if t - te > 1]
        behind = sum(1 for te, t in slow if any(a < t and b > te for a, b in req))
        if req:
            holds = [b - a for a, b in req]
            print("  memory requests (do_balloon/do_balloon_dom until client disconnect): %d, lock held median %.3f max %.3f s;"
                  " reports over 1 s that waited while one held the lock: %d of %d" % (
                      len(req), statistics.median(holds), max(holds), behind, len(slow)))
    for kind in ("pvh", "hvm"):
        rows = []
        for i in range(1, 11):
            k = "%s_started_%d" % (kind, i)
            if k not in marks:
                break
            dom = re.search(r"domid=(\d+)", marks[k][1])[1]
            first = next((t for t, v in ev.get(dom, []) if int(v) > 0), None)
            first_t = next((t for t, v in tgt.get(dom, []) if first is not None and t > first), None)
            rows.append(round(first_t - first, 3) if first_t else None)
        if rows:
            print("  %s: first real meminfo -> first target set by the daemon (s): %s" % (kind, rows))
