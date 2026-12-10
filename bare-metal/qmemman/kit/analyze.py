#!/usr/bin/env python3
"""perf2b2 qmemman A/B: per-window counts from the raw files of one arm.

Usage: analyze.py ARMDIR [HOST_SAMPLER_FILE]
ARMDIR holds what driver.sh saved in dom0: driver.log (T0/T1 marks),
rec.txt (xenstore trace), journal-unit.txt and journal-all.txt
(journalctl -o short-monotonic), pre-/post- snapshots.
Prints a summary and writes ARMDIR/summary.json.
"""
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")


def parse_marks(d):
    marks = {}
    for line in (d / "driver.log").read_text().splitlines():
        m = re.match(r"(T0|T1) mono=([\d.]+) pid=(\d+) ticks=(\d+) CPUUsageNSec=(\d+|\[not set\])", line)
        if m:
            marks[m[1]] = dict(mono=float(m[2]), pid=int(m[3]), ticks=int(m[4]), nsec=int(m[5]) if m[5].isdigit() else None)
    return marks["T0"], marks["T1"]


def xl_names(path):
    names = {}
    for line in path.read_text().splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1].isdigit():
            names[parts[1]] = parts[0]
    return names


def running_set(path):
    rows = path.read_text().splitlines()[1:]
    return sorted(r.split()[0] for r in rows if r.split() and "Running" in r)


def journal(path):
    for line in path.read_text(errors="replace").splitlines():
        m = JRE.match(line)
        if m:
            yield float(m[1]), m[3], m[5]


def main():
    d = Path(sys.argv[1])
    t0, t1 = parse_marks(d)
    a, b = t0["mono"], t1["mono"]
    names = xl_names(d / "pre-xl-list.txt")
    out = {"arm": d.name, "window_s": round(b - a, 3), "t0_mono": a, "t1_mono": b}

    # xenstore trace
    last = {}
    tw, mi, moved, mi_delta, domev = Counter(), Counter(), Counter(), defaultdict(list), []
    for line in (d / "rec.txt").read_text().splitlines():
        p = line.split()
        if not p or p[0] != "E":
            continue
        t, path, val = float(p[1]), p[2], (p[3] if len(p) > 3 else "")
        if path.startswith("@"):
            if a <= t < b:
                domev.append((round(t - a, 3), path))
            continue
        m = re.match(r"^/local/domain/(\d+)/memory/(target|meminfo)$", path)
        if not m or not val.lstrip("-").isdigit():
            continue
        dom, key, v = m[1], m[2], int(val)
        prev = last.get((dom, key))
        last[(dom, key)] = v
        if not a <= t < b:
            continue
        if key == "target":
            tw[dom] += 1
            if prev is not None:
                moved[dom] += abs(v - prev)
        else:
            mi[dom] += 1
            if prev is not None:
                mi_delta[dom].append(abs(v - prev))
    out["target_writes_total"] = sum(tw.values())
    out["target_writes_by_domain"] = {names.get(k, k): n for k, n in sorted(tw.items(), key=lambda x: int(x[0]))}
    out["target_moved_MiB_total"] = round(sum(moved.values()) / 1024)
    out["meminfo_updates_total"] = sum(mi.values())
    out["target_moved_MiB_by_domain"] = {names.get(k, k): round(n / 1024) for k, n in sorted(moved.items(), key=lambda x: int(x[0]))}
    out["meminfo_updates_by_domain"] = {names.get(k, k): n for k, n in sorted(mi.items(), key=lambda x: int(x[0]))}
    out["meminfo_median_change_MiB_by_domain"] = {
        names.get(k, k): round(statistics.median(v) / 1024, 1) for k, v in sorted(mi_delta.items(), key=lambda x: int(x[0])) if v}
    out["domain_events_in_window"] = domev

    # daemon journal
    bal, memset, stuck, below, errors = [], 0, 0, 0, []
    stuck_bal = set()
    for t, ident, msg in journal(d / "journal-unit.txt"):
        if not a <= t < b:
            continue
        if msg.startswith("stat: xenfree="):
            bal.append(t)
        elif msg.startswith("mem-set domain"):
            memset += 1
        elif "did not react to memory request" in msg or "still holds more memory than assigned" in msg:
            stuck += 1
            if bal:
                stuck_bal.add(bal[-1])
        elif "is below pref, allowing balance" in msg:
            below += 1
        if re.search(r"Traceback|Error|ERROR|exception|failed", msg):
            errors.append(msg[:200])
    gaps = [round(y - x, 3) for x, y in zip(bal, bal[1:])]
    out["balances"] = len(bal)
    out["balance_gap_s"] = {"min": min(gaps), "median": statistics.median(gaps), "max": max(gaps)} if gaps else None
    out["balances_gap_lt_4.9s"] = sum(1 for g in gaps if g < 4.9)
    out["mem_set_log_lines"] = memset
    out["donor_wait_warnings"] = stuck
    out["balances_with_donor_wait_timeout"] = len(stuck_bal)
    out["below_pref_lines"] = below
    out["daemon_error_lines"] = errors
    out["qmemmand_cpu_s_proc"] = round((t1["ticks"] - t0["ticks"]) / 100, 2)
    out["qmemmand_cpu_s_cgroup"] = round((t1["nsec"] - t0["nsec"]) / 1e9, 3) if t0["nsec"] is not None and t1["nsec"] is not None else None
    out["daemon_pid_same_at_T0_T1"] = t0["pid"] == t1["pid"]

    # contamination checks
    pre, post = running_set(d / "pre-qvm-ls-running.txt"), running_set(d / "post-qvm-ls-running.txt")
    out["running_pre"], out["running_post"], out["running_same"] = pre, post, pre == post
    other = Counter()
    other_text = []
    for t, ident, msg in journal(d / "journal-all.txt"):
        if a <= t < b and not ident.startswith("qmemman"):
            other[ident.strip()] += 1
            if len(other_text) < 20:
                other_text.append("%.3f %s: %s" % (t - a, ident.strip(), msg[:160]))
    out["journal_other_identifiers_in_window"] = dict(other.most_common())
    out["journal_other_lines_in_window"] = other_text
    if len(sys.argv) > 2:
        import datetime
        m = re.search(r"epoch=(\d+) mono=([\d.]+)", (d / "driver.log").read_text())
        ep, mo = int(m[1]), float(m[2])
        w0 = ep + (a - mo); w1 = ep + (b - mo)
        out["window_host_utc_approx"] = [datetime.datetime.fromtimestamp(x, datetime.UTC).isoformat()[:23] for x in (w0, w1)]
        seen = {}
        nlines = 0
        for l in Path(sys.argv[2]).read_text().splitlines():
            ts = datetime.datetime.fromisoformat(l.split()[0].replace("Z", "+00:00")).timestamp()
            nlines += 1
            if not (w0 - 2 <= ts <= w1 + 2):
                continue
            x = l.split("dom0exec=", 1)[1]
            for proc in filter(None, x.split("|")):
                key = re.sub(r"^\d+ ", "", proc)[:160]
                seen.setdefault(key, [l.split()[0], l.split()[0]])[1] = l.split()[0]
        out["host_sampler_lines_total"] = nlines
        out["host_dom0_exec_in_window_pm2s"] = {k: v for k, v in seen.items()}
    (d / "summary.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


main()
