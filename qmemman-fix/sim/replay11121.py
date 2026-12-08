# qmemman-fix: MODEL replay of the real meminfo events recorded in the qmemman debug log of
# QubesOS/qubes-issues#11121 (R4.3 4.3.53, real hardware, 82 s after start-up) through the real
# systemstate.py variants (sim.py).  Balloon speed: instant, or 1000 MiB/s (log: balloon-down
# steps of ~130 MiB reached within a median 0.12 s).
import json
import os
import sys

import sim as S
from logparse import parse

MiB = S.MiB


def build(variant_dir, tree, P, interval, rate, instant):
    xf, dd = P["init"]
    t_init = P["t_init"]
    abu = sum(max(0, s["last_target"] - s["mem_current"]) for s in dd.values())
    sst_left = 50 * MiB
    free_raw = int((xf + sst_left + abu) / (1.0 / 1.00781)) + 4096
    total = free_raw + sum(s["mem_current"] for s in dd.values())
    sim = S.Sim(variant_dir + "/systemstate.py", tree, total // MiB + 1, interval=interval,
                instant=instant)
    sim.algo.MIN_PREFMEM = 200000000
    sim.algo.DOM0_MEM_BOOST = 350000000
    sim.algo.CACHE_FACTOR = 1.3
    sim.total = total
    sim.ss.all_phys_mem = int(total / 1.00781)
    for d, s in dd.items():
        g = S.Guest(d, s["mem_current"], s["mem_max"], used_fn=None, hotplug=s["use_hotplug"],
                    rate=rate * MiB)
        g.target = s["last_target"] or s["mem_current"]
        g.maxmem_xen = g.target + MiB
        g.paused = s["paused"]
        if s["mem_used"] is not None:
            g.meminfo = str(s["mem_used"] // 1024)
            g.reported_used = s["mem_used"]
        sim.add_guest(g)
    sim.register_domains()
    for d, s in dd.items():
        dom = sim.ss.dom_dict[d]
        dom.last_target = s["last_target"]
        dom.mem_used = s["mem_used"]
        dom.mem_max = s["mem_max"]
        dom.mem_current = s["mem_current"]
        dom.mem_actual = s["mem_actual"]
        dom.paused = s["paused"]
        dom.no_progress = s["no_progress"]
        dom.slow_memset_react = s["slow_memset_react"]
    for t, d, v in P["events"]:
        sim.at(t - t_init, (lambda d=d, v=v: sim.write_meminfo(d, v)))
    return sim, P["t_end"] - t_init


def main():
    log, tree = sys.argv[1], sys.argv[2]
    P = parse(log)
    rows = []
    for variant, interval in (("base", None), ("fixA", None), ("v1", 5),
                              ("final", 2), ("final", 3), ("final", 5), ("final", 10),
                              ("series", 5)):
        for rate, instant in ((1000, False), (100000, True)):
            sim, span = build("variants/" + variant, tree, P, interval, rate, instant)
            sim.run(span + 0.5)
            r = sim.summary(span)
            r.update(variant=variant, interval=interval, balloon="instant" if instant else "%d MiB/s" % rate)
            rows.append(r)
            print("%-8s N=%-4s %-10s rebal %4d (%.2f/s) memsets %5d (noop %4d) xs-target %5d gross-target %7.0f MiB "
                  "(%5.0f MiB/s) balloon-moved %7.0f MiB lock-sleep %5.1f s min-headroom %+6.0f MiB below-pref>15MiB %5.1f qube-s "
                  "avail-err mean %4.0f max %5.0f MiB timer %d lock-busy %3.0f%% wait mean/p95/max %3.0f/%3.0f/%4.0f ms stuck %d" % (
                      variant, interval, r["balloon"], r["balances"], r["balances"] / span, r["memsets"],
                      r["memset_noop"], r["xs_target_writes"], r["gross_target_mib"], r["gross_target_mib"] / span,
                      r["balloon_moved_mib"], r["lock_sleep_s"], r["headroom_min_mib"], r["below15_qs"],
                      r["avail_err_mean_mib"], r["avail_err_max_mib"], r["timer_fired"], 100 * r["lock_busy_frac"],
                      r["lock_wait_mean_ms"], r["lock_wait_p95_ms"], r["lock_wait_max_ms"], r["stuck_balance"]), flush=True)
    json.dump(rows, open(os.environ.get("QMM_RESULTS", "../results") + "/replay11121.json", "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
