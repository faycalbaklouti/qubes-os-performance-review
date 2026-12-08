# qmemman-fix: MODEL replay of the REAL-HW traces recorded inside disp4869 (user's real Qubes OS 4.3
# machine; dom0-mgmt/evidence/rh-target-watch.txt 119 s and rh-5min.txt 297 s): the busy qube's
# own meminfo writes are replayed at their recorded times; the machine around it is NOT observable
# from inside the qube, so it is modelled to match what the traces imply (target/pref = 1.053,
# busy qube = 11.5 % of sum(pref), 12 other qubes + dom0 whose synthetic usage is calibrated so that
# the unmodified code reproduces the observed foreign (not own-triggered) target changes).
import bisect
import json
import os
import random
import sys

import sim as S

MiB = S.MiB
KiB = S.KiB


def read_trace(fn):
    L = []
    for line in open(fn):
        a = line.split()
        L.append((float(a[0]), a[1], int(a[2]) if len(a) > 2 else None))
    t0 = L[0][0]
    own = [(t - t0, v) for t, p, v in L if p == "memory/meminfo"]
    tg = [(t - t0, v) for t, p, v in L if p == "memory/target"]
    return own, tg, L[-1][0] - t0


def classify(target_times, meminfo_times, window=0.05):
    own = foreign = 0
    for t in target_times:
        i = bisect.bisect_right(meminfo_times, t) - 1
        if i >= 0 and t - meminfo_times[i] < window:
            own += 1
        else:
            foreign += 1
    return own, foreign


def schedule(rnd, base, lam, span, step=(40, 130)):
    """piecewise-constant usage: Poisson changes, mean-reverting +-step MiB"""
    ts, vs = [0.0], [base]
    t, v = 0.0, base
    while t < span:
        t += rnd.expovariate(lam)
        d = rnd.uniform(*step) * MiB
        sign = -1 if (v > base and rnd.random() < 0.6 + min(0.35, (v - base) / (400 * MiB))) else (
            1 if v < base and rnd.random() < 0.6 + min(0.35, (base - v) / (400 * MiB)) else rnd.choice((-1, 1)))
        v = max(150 * MiB, v + sign * d)
        ts.append(t)
        vs.append(v)
    return lambda x: vs[bisect.bisect_right(ts, x) - 1]


def build(variant, tree, own, span, interval, lam, n_other=12, share=0.10, tp=None, seed=7,
          rate=1000, warmup=30.0, tg=None):
    rnd = random.Random(seed)
    used0 = own[0][1] * KiB
    if tp is None:
        # target/pref of the busy qube at the start of the trace (xenstore target is 16 MiB below Xen view)
        tp = (tg[0][1] + 16384) / (1.3 * own[0][1]) / 0.999
    pref_busy = 1.3 * used0
    p_other = pref_busy * (1 - share) / share
    dom0_used = 2048 * MiB
    p_dom0 = 1.3 * dom0_used + 350 * MiB
    used_other = (p_other - p_dom0) / n_other / 1.3
    P = pref_busy + p_other
    T = tp * P
    unbalanced = 2 * 400 * MiB                     # sys-net / sys-usb style fixed-memory qubes
    total = int(T + 50 * MiB * 1.01 + unbalanced) + 64 * MiB
    sim = S.Sim("variants/%s/systemstate.py" % variant, tree, total // MiB, interval=interval, seed=seed)
    sim.total = total
    sim.ss.all_phys_mem = int(total / 1.00781)
    # initial allocation: proportional to pref (balance converges in the warm-up)
    def g_init(pref):
        return int(pref * (T - 64 * MiB) / P)
    busy = S.Guest("1", g_init(pref_busy), 8000 * MiB, used_fn=None, rate=rate * MiB)
    busy.meminfo = str(own[0][1])
    busy.reported_used = used0
    sim.add_guest(busy)
    d0 = S.Guest("0", g_init(p_dom0), 4096 * MiB, used_fn=schedule(rnd, dom0_used, lam / 3, span + warmup + 5,
                                                                      step=(30, 60)), hotplug=False,
                 rate=rate * MiB)
    sim.add_guest(d0)
    for i in range(n_other):
        d = str(i + 2)
        g = S.Guest(d, g_init(1.3 * used_other), 16000 * MiB,
                    used_fn=schedule(rnd, used_other * rnd.uniform(0.85, 1.15), lam, span + warmup + 5),
                    rate=rate * MiB)
        sim.add_guest(g)
    for i in range(2):
        sim.add_guest(S.Guest(str(100 + i), 400 * MiB, 400 * MiB, used_fn=None, hotplug=False))
    sim.register_domains()
    sim.ss.dom_dict["1"].mem_used = used0
    sim.queue.append(("domlist",))
    for t, v in own[1:]:
        sim.at(warmup + t, (lambda v=v: sim.write_meminfo("1", v)))
    return sim, warmup


def run_one(variant, tree, own, span, interval, lam, seed=7, tg=None, **kw):
    sim, warmup = build(variant, tree, own, span, interval, lam, seed=seed, tg=tg, **kw)
    sim.run(warmup)
    # reset counters after the warm-up
    sim.stats.clear()
    sim.stats["xs_target_writes_dom"] = S.collections.Counter()
    sim.headroom_min.clear()
    sim.below.clear(); sim.below_any.clear(); sim.pressure.clear(); sim.avail_err.clear()
    for g in sim.guests.values():
        g.moved = 0
    sim.record_trace = True
    sim.trace = []
    mi_times = []
    orig = sim.write_meminfo

    def wm(d, kib):
        if d == "1":
            mi_times.append(sim.t)
        orig(d, kib)
    sim.write_meminfo = wm
    sim.run(warmup + span)
    r = sim.summary(span)
    tr = [(t, v) for t, d, v in sim.trace if d == "1"]
    # target changes of the busy qube (as seen by xenstore-watch inside it: every write)
    times = [t for t, v in tr]
    own_n, for_n = classify(times, mi_times)
    gross = 0
    prev = None
    for t, v in tr:
        if prev is not None:
            gross += abs(v - prev)
        prev = v
    r.update(busy_target_writes=len(tr), busy_own=own_n, busy_foreign=for_n, busy_gross_mib=gross / MiB,
             busy_balloon_mib=sim.guests["1"].moved / MiB, busy_meminfo=len(mi_times))
    return r


LAM = {"rh-target-watch.txt": 0.07, "rh-5min.txt": 0.05}


def main():
    tree = sys.argv[1]
    out = []
    for fn in ("../../dom0-mgmt/evidence/rh-target-watch.txt", "../../dom0-mgmt/evidence/rh-5min.txt"):
        own, tg, span = read_trace(fn)
        lam = LAM[fn.split("/")[-1]]
        print("REAL %s: span %.0f s, own meminfo %d, target writes %d" % (fn.split("/")[-1], span, len(own), len(tg)))
        for variant, interval in (("base", None), ("fixA", None), ("v1", 5), ("final", 3), ("final", 5),
                                  ("final", 10), ("series", 5)):
            r = run_one(variant, tree, own, span, interval, lam, tg=tg)
            r.update(trace=fn.split("/")[-1], variant=variant, interval=interval, lam=lam)
            out.append(r)
            print("  %-8s N=%-4s busy: target writes %4d (own %3d foreign %3d) gross %6.0f MiB balloon %6.0f MiB | "
                  "system: rebal %4d memsets %5d gross %7.0f MiB balloon %7.0f MiB lock-sleep %5.1f s | "
                  "min-headroom %+6.0f MiB below>15 %5.1f qs below-any %5.1f qs pressure %4.1f qs | avail-err %4.0f/%5.0f | lock-busy %3.0f%% wait %3.0f/%3.0f/%4.0f ms" % (
                      variant, interval, r["busy_target_writes"], r["busy_own"], r["busy_foreign"], r["busy_gross_mib"],
                      r["busy_balloon_mib"], r["balances"], r["memsets"], r["gross_target_mib"], r["balloon_moved_mib"],
                      r["lock_sleep_s"], r["headroom_min_mib"], r["below15_qs"], r["below_any_qs"], r["pressure_qs"],
                      r["avail_err_mean_mib"], r["avail_err_max_mib"], 100 * r["lock_busy_frac"], r["lock_wait_mean_ms"],
                      r["lock_wait_p95_ms"], r["lock_wait_max_ms"]), flush=True)
    json.dump(out, open(os.environ.get("QMM_RESULTS", "../results") + "/replay_rh.json", "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
