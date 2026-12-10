#!/usr/bin/env python3
"""perf2b2: VM start + growth checks from rec-checks.txt, the unit journal and the checks raw log.

Usage: checks.py ARMDIR CHECKS_RAW_LOG
"""
import json
import re
import statistics
import sys
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")


def main():
    d, raw = Path(sys.argv[1]), Path(sys.argv[2]).read_text().replace("\r", "")
    mk = {k: float(v) for k, v in re.findall(r"(checks_start|after_start|grow_start|grow_end|checks_end)_mono=([\d.]+)", raw)}
    out = {"marks": mk}
    m = re.search(r"qvm-start perf2b2-qm-4 rc=(\d+) secs=([\d.]+)", raw)
    out["qvm_start_rc"], out["qvm_start_s"] = (int(m[1]), round(float(m[2]), 1)) if m else (None, None)
    m = re.search(r"^perf2b2-qm-4\s+(\d+)\s", raw, re.M)
    dom = m[1] if m else None
    out["qm4_domid"] = dom
    out["grow_output"] = re.findall(r"^(alloc_1GiB_s=.*|MemTotal_kB.*|SwapTotal_kB.*|SwapFree_kB.*|MemAvailable_kB.*|dmesg_out_of_memory_lines=.*)$", raw, re.M)
    m = re.search(r"grow rc=(\d+)", raw)
    out["grow_rc"] = int(m[1]) if m else None
    m = re.search(r"qvm-shutdown qm-4 rc=(\d+)", raw)
    out["shutdown_rc"] = int(m[1]) if m else None
    mi, tg, samples = [], [], []
    for line in (d / "rec-checks.txt").read_text().splitlines():
        p = line.split()
        if p and p[0] == "E" and dom and len(p) > 3:
            if p[2] == "/local/domain/%s/memory/meminfo" % dom and p[3].isdigit():
                mi.append((float(p[1]), int(p[3])))
            elif p[2] == "/local/domain/%s/memory/target" % dom and p[3].isdigit():
                tg.append((float(p[1]), int(p[3])))
        elif p and p[0] == "S" and dom:
            for kv in p[2:]:
                k, v = kv.split("=")
                if k == dom:
                    samples.append((float(p[1]), int(v)))
    g0, g1 = mk.get("grow_start"), mk.get("grow_end")
    base = [v for t, v in mi if t < g0]
    out["qm4_meminfo_events"] = len(mi)
    out["qm4_target_writes"] = len(tg)
    out["qm4_first_target_after_start"] = [(round(t - mk["after_start"], 2), v // 1024) for t, v in tg[:3]]
    if base:
        b = base[-1]
        rep = next(((t, v) for t, v in mi if t >= g0 and v >= b + 900 * 1024), None)
        out["used_before_grow_MiB"] = b // 1024
        tgt_before = [v for t, v in tg if t < g0]
        out["target_before_grow_MiB"] = tgt_before[-1] // 1024 if tgt_before else None
        if rep:
            out["grow_report_after_grow_start_s"] = round(rep[0] - g0, 2)
            out["used_reported_MiB"] = rep[1] // 1024
            prev = tgt_before[-1] if tgt_before else 0
            raise_ = next(((t, v) for t, v in tg if t >= rep[0] and v > prev), None)
            # also: a raise that happened between grow start and the report (earlier balance)
            early = next(((t, v) for t, v in tg if g0 <= t < rep[0] and v > prev), None)
            out["target_raise_before_report"] = (round(early[0] - g0, 2), early[1] // 1024) if early else None
            if raise_:
                out["target_raise_after_report_s"] = round(raise_[0] - rep[0], 3)
                out["target_after_raise_MiB"] = raise_[1] // 1024
            win = [v for t, v in tg if g0 <= t <= g1]
            out["max_target_in_grow_MiB"] = max(win) // 1024 if win else None
            sm = [v for t, v in samples if g0 <= t <= g1]
            out["max_actual_in_grow_MiB"] = max(sm) // 1024 if sm else None
    bal, sets, dob = [], 0, []
    for line in (d / "journal-unit-after-checks.txt").read_text(errors="replace").splitlines():
        m = JRE.match(line)
        if not m:
            continue
        t, msg = float(m[1]), m[5]
        if mk.get("checks_start", 0) <= t <= mk.get("checks_end", 1e12):
            if msg.startswith("stat: xenfree="):
                bal.append(round(t - mk["checks_start"], 2))
            elif msg.startswith("do_balloon(mem_size="):
                dob.append((round(t - mk["checks_start"], 2), msg[:80]))
            elif dom and msg.startswith("mem-set domain %s " % dom):
                sets += 1
    out["balances_during_checks"] = len(bal)
    out["balances_in_grow_interval_rel_checks_start"] = [x for x in bal if g0 and g0 - mk["checks_start"] <= x <= g1 - mk["checks_start"]]
    out["do_balloon_calls"] = dob
    out["mem_set_qm4_lines"] = sets
    (d / "checks-summary.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


main()
