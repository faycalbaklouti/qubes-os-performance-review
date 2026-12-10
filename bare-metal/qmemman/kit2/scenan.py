#!/usr/bin/env python3
"""perf2bm qmemman scenarios: metrics for one scenario run directory.

Reads scen.log (MARK lines), rec.txt (xenstore events, Xen free memory) and
journal-unit.txt / journal-all.txt (journalctl -o short-monotonic), plus the
guest sampler logs for scenario 1. Writes RUNDIR/scen-summary.json.
Usage: scenan.py RUNDIR [GUESTDIR]
"""
import json
import re
import statistics
import sys
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+) ?(.*)$")
ERR = re.compile(r"Traceback|ERROR|Exception|exception|[Ff]ailed|below acceptable|too small to satisfy|slow transfer speed|Second request over qmemman\.sock")


def kv(text):
    return dict(re.findall(r"(\w+)=(\S+)", text))


def pct(values, p):
    v = sorted(values)
    if not v:
        return None
    k = (len(v) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return round(v[f] + (v[c] - v[f]) * (k - f), 3)


class Run:
    def __init__(self, d):
        self.d = d
        self.marks = {}
        for line in (d / "scen.log").read_text(errors="replace").splitlines():
            m = MRE.match(line)
            if m:
                self.marks[m[1]] = {"mono": float(m[2]), "wall": float(m[3]), "info": m[4]}
        self.ev, self.xs = [], []
        for line in (d / "rec.txt").read_text().splitlines():
            p = line.split()
            if not p:
                continue
            if p[0] == "E":
                self.ev.append((float(p[1]), p[2], p[3] if len(p) > 3 else ""))
            elif p[0] == "X":
                self.xs.append((float(p[1]), int(p[2].split("=")[1]) // 1024))
        self.jl = []
        for line in (d / "journal-unit.txt").read_text(errors="replace").splitlines():
            m = JRE.match(line)
            if m:
                self.jl.append((float(m[1]), m[5]))
        self.bal = [t for t, msg in self.jl if msg.startswith("stat: xenfree=")]
        self.names = {}
        for line in (d / "pre-xl-list.txt").read_text().splitlines()[1:]:
            parts = line.split()
            if len(parts) > 1 and parts[1].isdigit():
                self.names[parts[1]] = parts[0]

    def m(self, name):
        return self.marks[name]["mono"]

    def counts(self, a, b):
        bal = [t for t in self.bal if a <= t < b]
        gaps = [y - x for x, y in zip(bal, bal[1:])]
        return {
            "secs": round(b - a, 2),
            "balances": len(bal),
            "balances_per_min": round(len(bal) * 60 / (b - a), 2) if b > a else None,
            "target_writes": sum(1 for t, p, _ in self.ev if a <= t < b and p.endswith("/memory/target")),
            "meminfo_reports": sum(1 for t, p, _ in self.ev if a <= t < b and p.endswith("/memory/meminfo")),
            "gap_min_s": round(min(gaps), 3) if gaps else None,
            "gap_median_s": round(statistics.median(gaps), 3) if gaps else None,
        }

    def errors(self):
        return [("%.3f" % t, msg[:220]) for t, msg in self.jl if ERR.search(msg)]

    def first_after(self, times, t0):
        later = [t for t in times if t > t0]
        return round(min(later) - t0, 3) if later else None


def timer_balances(run, a, b):
    """do_balance() calls (DEBUG log) not directly preceded by a watcher-thread line (refresh_meminfo(), curr=,
    add_domain(), del_domain()) are timer runs."""
    out, prev = [], ""
    for i, (t, msg) in enumerate(run.jl):
        if msg == "do_balance()" and a <= t < b and not prev.startswith(
                ("refresh_meminfo(", "curr=", "add_domain(", "del_domain(")):
            applied = False
            for t2, msg2 in run.jl[i + 1:]:
                if msg2 == "do_balance()":
                    break
                if msg2.startswith("stat: xenfree="):
                    applied = True
                    break
            out.append((round(t, 3), applied))
        prev = msg
    return out


def s9(run):
    r0, r1, e = run.m("restart_begin"), run.m("restart_end"), run.m("obs_end")
    a = run.m("armed")
    restart_lines = [("%.3f" % t, msg[:160]) for t, msg in run.jl if r0 - 0.5 <= t <= r1 + 3]
    sysd = [l for l in (run.d / "journal-all.txt").read_text(errors="replace").splitlines()
            if "perf2bm-qmd-" in l and ("Stopp" in l or "Start" in l or "exited" in l or "Deactivated" in l or "Consumed" in l)]
    return {
        "before_restart": run.counts(a + 10, r0),
        "after_restart": run.counts(r1, e),
        "restart_marks": [run.marks["restart_begin"]["info"], run.marks["restart_end"]["info"], run.marks["obs_end"]["info"]],
        "restart_secs": round(r1 - r0, 3),
        "first_balance_after_restart_s": run.first_after(run.bal, r1),
        "timer_runs_after_restart": len(timer_balances(run, r1, e)),
        "unit_journal_around_restart": restart_lines[:40],
        "systemd_lines": sysd[-12:],
    }


def start_block(run, kind, n):
    rows = []
    for i in range(1, n + 1):
        if "%s_start_%d" % (kind, i) not in run.marks:
            break
        a, b = run.m("%s_start_%d" % (kind, i)), run.m("%s_started_%d" % (kind, i))
        info = kv(run.marks["%s_started_%d" % (kind, i)]["info"])
        dom = info.get("domid")
        dob = [t for t, msg in run.jl if a <= t <= b and msg.startswith("do_balloon(mem_size=")]
        disc = [t for t, msg in run.jl if a <= t <= b + 60 and msg.startswith("client disconnected, resuming membalance")]
        req_s = round(min(t for t in disc if t >= dob[0]) - dob[0], 3) if dob and any(t >= dob[0] for t in disc) else None
        post = sum(1 for t, msg in run.jl if a <= t <= b and msg.startswith("balance postponed by"))
        first_mi = next((t for t, p, v in run.ev if p == "/local/domain/%s/memory/meminfo" % dom and t >= a), None)
        first_tg_after_mi = next((t for t, p, v in run.ev if first_mi and p == "/local/domain/%s/memory/target" % dom and t >= first_mi), None)
        postponed_before_first_target = sum(
            1 for t, msg in run.jl if first_mi and first_tg_after_mi and first_mi <= t <= first_tg_after_mi
            and msg.startswith("balance postponed by"))
        timers = timer_balances(run, a, b + 10)
        rows.append({
            "i": i, "rc": info.get("rc"), "secs": float(info["secs"]) if "secs" in info else None, "domid": dom,
            "dm_domid": info.get("dm_domid"),
            "mem_request_s": req_s, "postponed_lines_during_start": post,
            "first_meminfo_to_first_target_s": round(first_tg_after_mi - first_mi, 3) if first_mi and first_tg_after_mi else None,
            "postponed_between_first_meminfo_and_target": postponed_before_first_target,
            "timer_runs_start_to_10s_after": len(timers),
            "timer_runs_not_applied": sum(1 for _, ap in timers if not ap),
            "halt": run.marks.get("%s_halted_%d" % (kind, i), {}).get("info"),
        })
    secs = [r["secs"] for r in rows if r["secs"] is not None and r["rc"] == "0"]
    return {"runs": rows, "ok": sum(1 for r in rows if r["rc"] == "0"), "n": len(rows),
            "secs_median": round(statistics.median(secs), 3) if secs else None,
            "secs_min": min(secs) if secs else None, "secs_max": max(secs) if secs else None,
            "mem_request_s_median": pct([r["mem_request_s"] for r in rows if r["mem_request_s"] is not None], 50)}


def s5(run):
    a, e = run.m("armed"), run.m("action_end")
    tb = timer_balances(run, a, e)
    streak, best = 0, 0
    for _, applied in tb:
        streak = 0 if applied else streak + 1
        best = max(best, streak)
    return {"pvh": start_block(run, "pvh", 10), "hvm": start_block(run, "hvm", 10), "whole_run": run.counts(a + 20, e),
            "timer_runs_total": len(tb), "timer_runs_not_applied": sum(1 for _, ap in tb if not ap),
            "longest_run_of_timer_runs_without_balance": best,
            "postponed_lines_total": sum(1 for t, msg in run.jl if msg.startswith("balance postponed by"))}


def availcmp(path):
    rows = []
    for line in path.read_text().splitlines():
        p = line.split()
        if len(p) == 5 and p[1].lstrip("-").isdigit():
            rows.append((float(p[0]), int(p[1]), int(p[2]), int(p[3]), float(p[4])))
    if not rows:
        return None
    ad = [abs(r[3]) for r in rows]
    return {"n": len(rows), "file_median_MiB": statistics.median(r[1] for r in rows),
            "recomputed_median_MiB": statistics.median(r[2] for r in rows),
            "absdiff_median_MiB": statistics.median(ad), "absdiff_p90_MiB": pct(ad, 90), "absdiff_max_MiB": max(ad),
            "within_50MiB_frac": round(sum(1 for x in ad if x <= 50) / len(ad), 3),
            "file_age_median_s": round(statistics.median(r[4] for r in rows), 2), "file_age_max_s": round(max(r[4] for r in rows), 2)}


def s7(run):
    out = {k: run.marks[k]["info"] for k in ("preload_full", "use_end", "refill_done", "unset_done", "gone") if k in run.marks}
    for f in sorted(run.d.glob("availcmp-*.txt")):
        out[f.stem] = availcmp(f)
    lines = [l for l in (run.d / "journal-all.txt").read_text(errors="replace").splitlines()
             if re.search(r"[Pp]reload", l) and "qubesd" in l]
    out["qubesd_preload_lines"] = [l[:200] for l in lines[:30]]
    out["qubesd_not_preloading_lines"] = sum(1 for l in lines if "Not preloading" in l)
    out["whole_run"] = run.counts(run.m("armed") + 20, run.m("action_end"))
    return out


def s2(run):
    i1 = next((k for k, v in run.names.items() if v == "perf2bm-qm-i1"), None)
    rows = []
    for i in range(1, 7):
        a, b = run.m("grow_begin_%d" % i), run.m("grow_end_%d" % i)
        info = kv(run.marks["grow_end_%d" % i]["info"])
        tg = [int(v) // 1024 for t, p, v in run.ev if p == "/local/domain/%s/memory/target" % i1 and a <= t <= b and v.isdigit()]
        rows.append({"i": i, "alloc_3GiB_s": float(info.get("alloc_3GiB_s", "nan")), "pswpin": int(info.get("pswpin", -1)),
                     "pswpout": int(info.get("pswpout", -1)), "oom_kill": int(info.get("oom_kill", -1)), "py_rc": info.get("py_rc"),
                     "dmesg_oom_lines": info.get("dmesg_oom_lines"), "balances": run.counts(a, b)["balances"],
                     "i1_target_max_MiB": max(tg) if tg else None})
    return {"repeats": rows, "pswpout_total": sum(r["pswpout"] for r in rows), "pswpin_total": sum(r["pswpin"] for r in rows),
            "oom_kill_total": sum(r["oom_kill"] for r in rows),
            "alloc_s_median": statistics.median(r["alloc_3GiB_s"] for r in rows),
            "alloc_s_max": max(r["alloc_3GiB_s"] for r in rows), "whole_run": run.counts(run.m("armed") + 20, run.m("action_end"))}


def guest_window(gdir, wa, wb):
    offs = {}
    if (gdir / "offsets.txt").exists():
        for line in (gdir / "offsets.txt").read_text().splitlines():
            parts = line.split()
            if len(parts) >= 2:
                offs[parts[0]] = float(parts[1])
    res = {}
    for f in sorted(gdir.glob("*.log")):
        rows = []
        for line in f.read_text().splitlines():
            p = line.split()
            if not p or p[0].startswith("#") or len(p) < 11:
                continue
            w = float(p[0]) - offs.get(f.stem, 0.0)
            if wa <= w < wb:
                rows.append([int(x) for x in p[2:11]])
        if rows:
            res[f.stem] = {"memavail_min_MiB": min(r[2] for r in rows) // 1024, "pswpin": rows[-1][5] - rows[0][5],
                           "pswpout": rows[-1][6] - rows[0][6], "oom_kill": rows[-1][7] - rows[0][7],
                           "balloon_ticks": rows[-1][8] - rows[0][8]}
    return res


def s1(run, gdir):
    out = {}
    for ph in ("idle", "browser"):
        a, b = run.m(ph + "_begin"), run.m(ph + "_end")
        out[ph] = run.counts(a, b)
        if gdir:
            g = guest_window(gdir, run.marks[ph + "_begin"]["wall"], run.marks[ph + "_end"]["wall"])
            out[ph]["guests"] = g
            if g:
                out[ph]["balloon_ticks_total"] = sum(v["balloon_ticks"] for v in g.values())
                out[ph]["busiest_balloon"] = max(((q, v["balloon_ticks"]) for q, v in g.items()), key=lambda x: x[1])
                out[ph]["pswpout_total"] = sum(v["pswpout"] for v in g.values())
                out[ph]["pswpin_total"] = sum(v["pswpin"] for v in g.values())
    out["browser_end_info"] = run.marks["browser_end"]["info"]
    return out


def s8(run):
    a, b, e = run.m("writer_begin"), run.m("writer_end"), run.m("obs_end")
    w = [l for l in (run.d / "scen.log").read_text(errors="replace").splitlines() if l.startswith("writes=")]
    return {"before": run.counts(run.m("armed") + 20, a), "writer": run.counts(a, b), "after": run.counts(b, e), "writer_output": w}


def s4(run):
    rows = []
    for i in (1, 2, 3):
        a, h = run.m("shutdown_begin_%d" % i), run.m("halted_%d" % i)
        rel = [t for t, p, _ in run.ev if p == "@releaseDomain" and a <= t <= h + 5]
        pre = [v for t, v in run.xs if a - 10 <= t < a]
        row = {"i": i, "shutdown": run.marks["halted_%d" % i]["info"], "start": run.marks["started_%d" % i]["info"],
               "release_events": len(rel)}
        if rel and pre:
            t_rel, base = rel[-1], statistics.median(pre)
            after = [(t, v) for t, v in run.xs if t_rel <= t <= t_rel + 25]
            peak_t, peak_v = max(after, key=lambda x: x[1]) if after else (None, None)
            back = next((t for t, v in after if peak_t is not None and t >= peak_t and v <= base + 256), None)
            row.update({
                "xen_free_before_MiB": round(base), "xen_free_peak_MiB": peak_v,
                "free_back_within_256MiB_s": round(back - t_rel, 2) if back else None,
                "first_balance_after_release_s": run.first_after(run.bal, t_rel),
                "first_target_write_after_release_s": run.first_after([t for t, p, _ in run.ev if p.endswith("/memory/target")], t_rel),
                "balances_0_10s_after_release": sum(1 for t in run.bal if t_rel <= t < t_rel + 10),
                "postponed_lines_0_10s": sum(1 for t, msg in run.jl if t_rel <= t < t_rel + 10 and msg.startswith("balance postponed by")),
            })
        rows.append(row)
    return {"shutdowns": rows, "whole_run": run.counts(run.m("armed") + 20, run.m("action_end"))}


def main():
    d = Path(sys.argv[1])
    gdir = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    run = Run(d)
    kind = re.match(r"(s\d+)", d.name)[1]
    out = {"run": d.name, "errors": run.errors(), "marks": {k: v["info"] for k, v in run.marks.items() if v["info"]}}
    out.update({"s9": lambda: s9(run), "s5": lambda: s5(run), "s7": lambda: s7(run), "s2": lambda: s2(run),
                "s1": lambda: s1(run, gdir), "s8": lambda: s8(run), "s4": lambda: s4(run)}[kind]())
    (d / "scen-summary.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1)[:6000])


main()
