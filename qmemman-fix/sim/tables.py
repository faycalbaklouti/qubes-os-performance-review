# qmemman-fix: markdown tables from the round-2 replay/stress JSON results (no hand transcription).
import json
import sys

R = sys.argv[1]


def pct(a, b):
    return "%+.0f%%" % (100.0 * (b - a) / a) if a else "n/a"


def load(f):
    return json.load(open(R + "/" + f))


def name(r):
    return r["variant"] + ("" if r["interval"] is None else " N=%ss" % r["interval"])


rows = [r for r in load("replay11121.json") if r["balloon"] == "1000 MiB/s"]
base = [r for r in rows if r["variant"] == "base"][0]
print("### #11121 log, open-loop replay (82 s, 1 GiB/s balloons)\n")
print("| variant | rebalances | target writes (unchanged) | gross target movement | lock held | lock wait mean / p95 / max | stuck balances | timer runs | min headroom | avail file error mean / max |")
print("|---|---|---|---|---|---|---|---|---|---|")
for r in rows:
    print("| %s | %d (%s) | %d (%d) | %.1f GiB (%s) | %.0f%% | %.0f / %.0f / %.0f ms | %d | %d | %+.0f MiB | %.0f / %.0f MiB |" % (
        name(r), r["balances"], pct(base["balances"], r["balances"]), r["memsets"], r["memset_noop"],
        r["gross_target_mib"] / 1024, pct(base["gross_target_mib"], r["gross_target_mib"]),
        100 * r["lock_busy_frac"], r["lock_wait_mean_ms"], r["lock_wait_p95_ms"], r["lock_wait_max_ms"],
        r["stuck_balance"], r["timer_fired"], r["headroom_min_mib"], r["avail_err_mean_mib"], r["avail_err_max_mib"]))
inst = [r for r in load("replay11121.json") if r["balloon"] == "instant"]
print("\ninstant balloons: " + "; ".join("%s %d / %.1f GiB" % (name(r), r["balances"], r["gross_target_mib"] / 1024)
                                        for r in inst))

rh = load("replay_rh.json")
print("\n### User's machine (REAL-HW own meminfo trace + matched model of the rest)\n")
print("| trace | variant | busy qube target writes (own / foreign) | busy qube gross | system rebalances | system gross | min headroom | qube-s below pref-15MiB | lock wait max |")
print("|---|---|---|---|---|---|---|---|---|")
for tr in ("rh-target-watch.txt", "rh-5min.txt"):
    b = [r for r in rh if r["trace"] == tr and r["variant"] == "base"][0]
    for r in rh:
        if r["trace"] != tr:
            continue
        print("| %s | %s | %d (%d / %d) %s | %.0f MiB %s | %d %s | %.1f GiB %s | %+.0f MiB | %.1f | %.0f ms |" % (
            tr, name(r), r["busy_target_writes"], r["busy_own"], r["busy_foreign"],
            pct(b["busy_target_writes"], r["busy_target_writes"]), r["busy_gross_mib"],
            pct(b["busy_gross_mib"], r["busy_gross_mib"]), r["balances"], pct(b["balances"], r["balances"]),
            r["gross_target_mib"] / 1024, pct(b["gross_target_mib"], r["gross_target_mib"]), r["headroom_min_mib"],
            r["below15_qs"], r["lock_wait_max_ms"]))

st = load("stress.json")
print("\n### Synthetic stress cases: base -> v1 -> final (N = 5 s)\n")
print("| case | rebalances | gross movement | lock held | lock wait max | min headroom | qube-s below pref-15MiB | qube-s memory < demand | extra |")
print("|---|---|---|---|---|---|---|---|---|")
EXTRA = ("dom_headroom_min_mib", "vm_ok", "balloon_s", "deferred", "delay_s", "redistribute_delay_s",
         "freed_assigned_after_s", "xen_free_at_end_mib", "timers", "expanded_after_first_meminfo_s")
for case in dict.fromkeys(r["case"] for r in st):
    v = {}
    for r in st:
        if r["case"] == case and (r["interval"] in (None, 5)):
            v[r["variant"]] = r
    b, o, f = v["base"], v["v1"], v["final"]

    def three(key, fmt="%d", scale=1.0):
        return " -> ".join(fmt % (x[key] / scale) for x in (b, o, f))
    extra = []
    for k in EXTRA:
        if k in f:
            vals = []
            for x in (b, o, f):
                y = x.get(k)
                vals.append(("%.0f" % y) if isinstance(y, float) and k.endswith("mib") else str(y))
            extra.append("%s %s" % (k, " -> ".join(vals)))
    print("| %s | %s | %s GiB | %s | %s ms | %s MiB | %s | %s | %s |" % (
        case, three("balances"), three("gross_target_mib", "%.1f", 1024), three("lock_busy_frac", "%.0f%%", 0.01),
        three("lock_wait_max_ms", "%.0f"), three("headroom_min_mib", "%+.0f"), three("below15_qs", "%.1f"),
        three("pressure_qs", "%.1f"), "; ".join(extra)))
