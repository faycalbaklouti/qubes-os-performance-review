#!/usr/bin/env python3
"""perf2bm qmemman core A/B: markdown tables and spreads from the windows' summary.json (analyze.py,
lab method) and summary2.json (analyze2.py, extra metrics). Usage: core-table.py RUNSDIR ARM..."""
import datetime
import json
import sys
from pathlib import Path


def utc(x):
    return datetime.datetime.fromtimestamp(x, datetime.UTC).strftime("%H:%M:%S")


def row(label, vals):
    return "| " + label + " | " + " | ".join(str(v) for v in vals) + " |"


def main():
    base = Path(sys.argv[1])
    arms = sys.argv[2:]
    s1 = [json.loads((base / a / "summary.json").read_text()) for a in arms]
    s2 = [json.loads((base / a / "summary2.json").read_text()) for a in arms]
    churn = ("perf2bm-qm-c1", "perf2bm-qm-c2", "perf2bm-qm-c3")
    lines = ["| | " + " | ".join(arms) + " |", "|---" * (len(arms) + 1) + "|"]
    lines.append(row("window (UTC)", ["%s-%s" % (utc(b["t0_wall"]), utc(b["t1_wall"])) for b in s2]))
    lines.append(row("window length", ["%.2f s" % a["window_s"] for a in s1]))
    lines.append(row("meminfo reports (input), churn qubes c1/c2/c3",
                     ["%d (%s)" % (a["meminfo_updates_total"], "/".join(str(a["meminfo_updates_by_domain"].get(q, 0)) for q in churn)) for a in s1]))
    lines.append(row("**applied balances**", ["**%d**" % a["balances"] for a in s1]))
    lines.append(row("gap between balances min / median / max",
                     ["%.3f / %.3f / %.3f s" % (b["balance_gap_s"]["min"], b["balance_gap_s"]["median"], b["balance_gap_s"]["max"]) for b in s2]))
    lines.append(row("gap p10 / p90", ["%.3f / %.3f s" % (b["balance_gap_s"]["p10"], b["balance_gap_s"]["p90"]) for b in s2]))
    lines.append(row("gaps under 1 s / under 4.9 s", ["%d / %d" % (b["balance_gap_s"]["lt_1s"], b["balance_gap_s"]["lt_4.9s"]) for b in s2]))
    lines.append(row("**`memory/target` writes** (= daemon `mem-set` lines)",
                     ["**%d** (= %d)" % (a["target_writes_total"], a["mem_set_log_lines"]) for a in s1]))
    lines.append(row("memory moved (sum of target changes)", ["{:,} MiB".format(a["target_moved_MiB_total"]) for a in s1]))
    lines.append(row("balances that hit the donor-wait timeout",
                     ["%d of %d (%d%%)" % (a["balances_with_donor_wait_timeout"], a["balances"],
                                          round(100 * a["balances_with_donor_wait_timeout"] / a["balances"]) if a["balances"] else 0) for a in s1]))
    lines.append(row("below-pref balances / daemon error lines", ["%d / %d" % (a["below_pref_lines"], len(a["daemon_error_lines"])) for a in s1]))
    lines.append(row("balances per meminfo report", ["%.2f" % (a["balances"] / a["meminfo_updates_total"]) for a in s1]))
    lines.append(row("target writes per meminfo report", ["%.2f" % (a["target_writes_total"] / a["meminfo_updates_total"]) for a in s1]))
    lines.append(row("qmemmand CPU, /proc / cgroup (not a claim)", ["%.2f / %.2f s" % (a["qmemmand_cpu_s_proc"], a["qmemmand_cpu_s_cgroup"]) for a in s1]))
    lines.append(row("Xen free memory min / median / max (1 s samples)",
                     ["%d / %d / %d MiB" % (b["xen_free_MiB"]["min"], b["xen_free_MiB"]["median"], b["xen_free_MiB"]["max"]) for b in s2]))
    lines.append(row("xen-balloon CPU ticks, busiest qube", ["%s %d" % (b["busiest_balloon"][0].replace("perf2bm-qm-", ""), b["busiest_balloon"][1]) for b in s2]))
    lines.append(row("xen-balloon CPU ticks, all 10 qubes", [b["guest_totals"]["balloon_ticks"] for b in s2]))
    lines.append(row("guest pswpin / pswpout (all qubes)", ["%d / %d" % (b["guest_totals"]["pswpin"], b["guest_totals"]["pswpout"]) for b in s2]))
    lines.append(row("guest OOM kills", [b["guest_totals"]["oom_kill"] for b in s2]))
    lines.append(row("lowest MemAvailable in any qube", ["%d MiB" % b["guest_memavail_min_MiB"] for b in s2]))
    lines.append(row("dom0 lowest MemAvailable / pswpin / pswpout",
                     ["%d MiB / %d / %d" % (b["dom0"]["memavail_min_MiB"], b["dom0"]["pswpin"], b["dom0"]["pswpout"]) for b in s2]))
    lines.append(row("domain events in window / running set same", ["%d / %s" % (len(a["domain_events_in_window"]), a["running_same"]) for a in s1]))
    lines.append(row("other journal lines in window (identifiers)",
                     ["; ".join("%s %d" % kv for kv in a["journal_other_identifiers_in_window"].items()) or "none" for a in s1]))
    print("\n".join(lines))

    per_qube = ["", "| qube | " + " | ".join(arms) + " |", "|---" * (len(arms) + 1) + "|"]
    qubes = sorted(s2[0]["guests"])
    for q in qubes:
        per_qube.append(row(q.replace("perf2bm-qm-", ""), [
            "%s MiB, %s/%s, %s t" % (b["guests"][q]["memavail_min_MiB"], b["guests"][q]["pswpin"], b["guests"][q]["pswpout"], b["guests"][q]["balloon_ticks"])
            if b["guests"].get(q) else "-" for b in s2]))
    print("\n".join(per_qube))

    agg = {}
    for kind in ("stock", "patched"):
        idx = [i for i, a in enumerate(arms) if a.endswith(kind)]
        for key in ("balances", "target_writes_total", "target_moved_MiB_total", "meminfo_updates_total", "balances_with_donor_wait_timeout"):
            vals = [s1[i][key] for i in idx]
            agg["%s_%s" % (kind, key)] = [min(vals), max(vals), vals]
        vals = [s2[i]["guest_totals"]["balloon_ticks"] for i in idx]
        agg["%s_balloon_ticks_all" % kind] = [min(vals), max(vals), vals]
        vals = [s2[i]["busiest_balloon"][1] for i in idx]
        agg["%s_balloon_ticks_busiest" % kind] = [min(vals), max(vals), vals]
        vals = [s1[i]["qmemmand_cpu_s_cgroup"] for i in idx]
        agg["%s_cpu_cgroup_s" % kind] = [min(vals), max(vals), vals]
    print("\n" + json.dumps(agg, indent=1))
    (base / "core-aggregate.json").write_text(json.dumps(agg, indent=1) + "\n")


main()
