# qmemman-fix: markdown tables from the replay/stress JSON results (no hand transcription).
import json
import sys

R = sys.argv[1]


def pct(a, b):
    return "%+.0f%%" % (100.0 * (b - a) / a) if a else "n/a"


def load(f):
    return json.load(open(R + "/" + f))


rows = [r for r in load("replay11121.json") if r["balloon"] == "1000 MiB/s"]
base = [r for r in rows if r["variant"] == "base"][0]
print("### #11121 log replay (82 s, 1 GiB/s balloons)\n")
print("| variant | rebalances | mem-set calls | target writes that changed nothing | gross target movement | lock held | mean / p95 wait for the lock | stuck balances | min headroom | qube-s below pref-15MiB | avail file error mean / max |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for r in rows:
    name = r["variant"] + ("" if r["interval"] is None else " N=%ss" % r["interval"])
    print("| %s | %d (%s) | %d (%s) | %d | %.1f GiB (%s) | %.0f%% | %.0f / %.0f ms | %d | %+.0f MiB | %.1f | %.0f / %.0f MiB |" % (
        name, r["balances"], pct(base["balances"], r["balances"]), r["memsets"], pct(base["memsets"], r["memsets"]),
        r["memset_noop"], r["gross_target_mib"] / 1024, pct(base["gross_target_mib"], r["gross_target_mib"]),
        100 * r["lock_busy_frac"], r["lock_wait_mean_ms"], r["lock_wait_p95_ms"], r["stuck_balance"],
        r["headroom_min_mib"], r["below15_qs"], r["avail_err_mean_mib"], r["avail_err_max_mib"]))
inst = [r for r in load("replay11121.json") if r["balloon"] == "instant"]
print("\ninstant-balloon replay (comparable to the earlier verify-fable replay): " + "; ".join(
    "%s%s %d rebalances / %.1f GiB" % (r["variant"], "" if r["interval"] is None else " N=%s" % r["interval"],
                                       r["balances"], r["gross_target_mib"] / 1024) for r in inst))

rh = load("replay_rh.json")
print("\n### User's machine (REAL-HW own meminfo trace + matched model of the rest)\n")
print("| trace | variant | busy qube: target writes (own / foreign) | busy qube gross | system rebalances | system gross | min headroom | qube-s below pref-15MiB |")
print("|---|---|---|---|---|---|---|---|")
for tr in ("rh-target-watch.txt", "rh-5min.txt"):
    b = [r for r in rh if r["trace"] == tr and r["variant"] == "base"][0]
    for r in rh:
        if r["trace"] != tr or r["variant"] not in ("base", "fixA", "full"):
            continue
        name = r["variant"] + ("" if r["interval"] is None else " N=%ss" % r["interval"])
        print("| %s | %s | %d (%d / %d) %s | %.0f MiB %s | %d %s | %.1f GiB %s | %+.0f MiB | %.1f |" % (
            tr, name, r["busy_target_writes"], r["busy_own"], r["busy_foreign"],
            pct(b["busy_target_writes"], r["busy_target_writes"]), r["busy_gross_mib"],
            pct(b["busy_gross_mib"], r["busy_gross_mib"]), r["balances"], pct(b["balances"], r["balances"]),
            r["gross_target_mib"] / 1024, pct(b["gross_target_mib"], r["gross_target_mib"]), r["headroom_min_mib"],
            r["below15_qs"]))

st = load("stress.json")
print("\n### Synthetic stress cases (base vs patch, N = 5 s; N = 3 / 10 s in stress.txt)\n")
print("| case | rebalances | gross target movement | lock held | min headroom (all qubes) | qube-s below pref-15MiB | qube-s with memory < demand | extra |")
print("|---|---|---|---|---|---|---|---|")
for case in dict.fromkeys(r["case"] for r in st):
    b = [r for r in st if r["case"] == case and r["variant"] == "base"][0]
    f = [r for r in st if r["case"] == case and r["variant"] == "full" and r["interval"] == 5][0]
    extra = []
    for k in ("dom_headroom_min_mib", "vm_ok", "balloon_s", "deferred", "delay_s", "redistribute_delay_s"):
        if k in f:
            extra.append("%s %s -> %s" % (k, b.get(k), f.get(k)))
    print("| %s | %d -> %d | %.1f -> %.1f GiB | %.0f%% -> %.0f%% | %+.0f -> %+.0f MiB | %.1f -> %.1f | %.1f -> %.1f | %s |" % (
        case, b["balances"], f["balances"], b["gross_target_mib"] / 1024, f["gross_target_mib"] / 1024,
        100 * b["lock_busy_frac"], 100 * f["lock_busy_frac"], b["headroom_min_mib"], f["headroom_min_mib"],
        b["below15_qs"], f["below15_qs"], b["pressure_qs"], f["pressure_qs"], "; ".join(extra)))
