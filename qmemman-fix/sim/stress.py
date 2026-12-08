# qmemman-fix: MODEL stress cases (synthetic workloads) through the real systemstate.py variants.
import bisect
import json
import os
import random
import sys

import sim as S

MiB = S.MiB
TREE = "../qubes-core-admin"
WARM = 20.0


def const(v):
    return lambda t: v * MiB


def osc(base, rnd, lo=40, hi=120, pmin=0.5, pmax=2.0, start=0.0, end=1e9):
    """allocate/free lo..hi MiB every pmin..pmax s (like the live test workload)"""
    ts, vs = [0.0], [base * MiB]
    t, up = start, False
    while t < 400:
        t += rnd.uniform(pmin, pmax)
        up = not up and t < end
        ts.append(t)
        vs.append((base + (rnd.uniform(lo, hi) if up else 0)) * MiB)
    return lambda x: vs[bisect.bisect_right(ts, x) - 1]


def ramp(base, t0, dur, delta, t_back=None, back_dur=2.0):
    def f(t):
        v = base
        if t >= t0:
            v += delta * min(1.0, (t - t0) / dur)
        if t_back is not None and t >= t_back:
            v -= delta * min(1.0, (t - t_back) / back_dur)
        return v * MiB
    return f


def machine(variant, total_mib, qubes, interval, seed=3, dom0_used=1500, rate=1000):
    sim = S.Sim("variants/%s/systemstate.py" % variant, TREE, total_mib, interval=interval, seed=seed)
    sim.add_guest(S.Guest("0", 2048 * MiB, 4096 * MiB, used_fn=const(dom0_used), hotplug=False, rate=rate * MiB))
    for i, (fn, maxmem) in enumerate(qubes):
        sim.add_guest(S.Guest(str(i + 1), 400 * MiB, maxmem * MiB, used_fn=fn, rate=rate * MiB))
    # two fixed-memory service qubes (sys-net, sys-usb): no meminfo
    sim.add_guest(S.Guest("90", 400 * MiB, 400 * MiB, hotplug=False))
    sim.add_guest(S.Guest("91", 300 * MiB, 300 * MiB, hotplug=False))
    sim.queue.append(("domlist",))
    return sim


def measure(sim, until, dom=None):
    sim.run(WARM)
    for k in list(sim.stats):
        if k != "xs_target_writes_dom":
            sim.stats[k] = 0
    sim.stats["xs_target_writes_dom"].clear()
    sim.headroom_min.clear()
    sim.below.clear(); sim.below_any.clear(); sim.pressure.clear(); sim.avail_err.clear()
    sim.pressure_max = 0
    sim.free_min = None
    for g in sim.guests.values():
        g.moved = 0
    sim.record_trace = True
    sim.run(until)
    r = sim.summary(until - WARM)
    if dom is not None:
        r["dom_headroom_min_mib"] = sim.headroom_min.get(dom, 0) / MiB
        r["dom_target_writes"] = sim.stats["xs_target_writes_dom"][dom]
    return r


VARIANTS = (("base", None), ("v1", 5), ("final", 3), ("final", 5), ("final", 10), ("series", 5))


def fmt(r):
    return ("rebal %4d memsets %5d gross %7.0f MiB balloon %7.0f MiB lock-sleep %5.1f s stuck %3d lock-busy %3.0f%% wait mean/p95/max %4.0f/%4.0f/%4.0f ms timers %3d | min-headroom %+6.0f MiB "
            "below>15MiB %5.2f qs below-any %5.2f qs pressure %5.2f qs (max %4.0f MiB) xen-free-min %5.0f MiB | avail-err %4.0f/%5.0f" % (
                r["balances"], r["memsets"], r["gross_target_mib"], r["balloon_moved_mib"], r["lock_sleep_s"],
                r["stuck_balance"], 100 * r["lock_busy_frac"], r["lock_wait_mean_ms"], r["lock_wait_p95_ms"],
                r["lock_wait_max_ms"], r["timers_started"], r["headroom_min_mib"], r["below15_qs"], r["below_any_qs"], r["pressure_qs"],
                r["pressure_max_mib"], r["free_min_mib"], r["avail_err_mean_mib"], r["avail_err_max_mib"]))


def run_case(name, build, until, dom=None, extra=None):
    out = []
    for variant, n in VARIANTS:
        sim = build(variant, n)
        r = measure(sim, until, dom)
        if extra:
            r.update(extra(sim))
        r.update(case=name, variant=variant, interval=n)
        out.append(r)
        tail = ""
        if dom is not None:
            tail = " | q%s: min-headroom %+6.0f MiB, target writes %d" % (dom, r["dom_headroom_min_mib"], r["dom_target_writes"])
        if extra:
            tail += " | " + " ".join("%s=%s" % (k, v) for k, v in extra(sim).items())
        print("%-22s %-5s N=%-4s %s%s" % (name, variant, n, fmt(r), tail), flush=True)
    return out


def main():
    rows = []
    # 1. one qube grows by 1 GiB in 2 s (t=40), keeps it 20 s, gives it back in 2 s; 32 GiB, 10 qubes, others oscillate
    def b1(variant, n, total=32768, nq=10):
        rnd = random.Random(11)
        qubes = [(ramp(800, 40.0, 2.0, 1024, t_back=62.0), 4000)]
        qubes += [(osc(rnd.randint(350, 1200), rnd), 4000) for _ in range(nq - 1)]
        return machine(variant, total, qubes, n)
    rows += run_case("grow+1GiB/2s 32G", b1, 90.0, dom="1")
    rows += run_case("grow+1GiB/2s 16G", lambda v, n: b1(v, n, total=16384), 90.0, dom="1")
    # 1b. tight 16 GiB machine (sum(pref) = RAM / 1.08): the growth pushes it into the low-memory regime
    def b1b(variant, n):
        rnd = random.Random(21)
        qubes = [(ramp(800, 40.0, 2.0, 1024, t_back=62.0), 4000)]
        qubes += [(osc(rnd.randint(780, 1000), rnd), 4000) for _ in range(9)]
        return machine(variant, 16384, qubes, n)
    rows += run_case("grow+1GiB/2s 16G tight", b1b, 90.0, dom="1")

    # 2. VM start (do_balloon) right after a surplus balance, i.e. while a balance is postponed
    def b2(variant, n, total=16384):
        rnd = random.Random(12)
        qubes = [(osc(rnd.randint(500, 1400), rnd), 4000) for _ in range(8)]
        sim = machine(variant, total, qubes, n)

        def start():
            sim.queue.appendleft(("vmstart", "50", 400, 4000, osc(330, random.Random(5), start=48.0), 5.0, sim.t))
        sim.at(41.3, start)
        return sim

    def ex2(sim):
        v = sim.vmstarts[0] if sim.vmstarts else {}
        g = sim.guests.get("50")
        dom = sim.ss.dom_dict.get("50")
        return dict(vm_ok=v.get("ok"), balloon_s=round(v.get("balloon_s", -1), 2), deferred=v.get("deferred_pending"),
                    lock_wait_s=round(v["lock_wait_s"], 3) if v.get("lock_wait_s") is not None else None,
                    vm_target_mib=round(dom.last_target / MiB) if dom else None,
                    vm_mem_mib=round(g.mem / MiB) if g else None)
    rows += run_case("vmstart 16G", b2, 70.0, extra=ex2)
    # 2b. tight machine (sum(pref) = RAM / 1.15): a 1000 MiB VM needs most of the surplus; a 2500 MiB one cannot fit
    def b2b(variant, n, vm_mib):
        rnd = random.Random(22)
        qubes = [(osc(rnd.randint(930, 1120), rnd), 4000) for _ in range(8)]
        sim = machine(variant, 16384, qubes, n)

        def start():
            sim.queue.appendleft(("vmstart", "50", vm_mib, 4000, const(300), 5.0, sim.t))
        sim.at(41.3, start)
        return sim
    rows += run_case("vmstart 1000M tight", lambda v, n: b2b(v, n, 1000), 70.0, extra=ex2)
    rows += run_case("vmstart 2500M tight", lambda v, n: b2b(v, n, 2500), 70.0, extra=ex2)

    # 3. low-memory machine: 16 GiB, 10 qubes, high usage, all oscillating
    def b3(variant, n):
        rnd = random.Random(13)
        qubes = [(osc(rnd.randint(650, 900), rnd), 4000) for _ in range(10)]
        return machine(variant, 16384, qubes, n, dom0_used=1800)
    rows += run_case("low-mem 16G/10q", b3, 140.0)

    # 4. many qubes: 30 qubes on 64 GiB, half of them oscillating
    def b4(variant, n):
        rnd = random.Random(14)
        qubes = [((osc(rnd.randint(300, 1200), rnd) if i % 2 == 0 else const(rnd.randint(300, 1500))), 4000)
                 for i in range(30)]
        return machine(variant, 65536, qubes, n)
    rows += run_case("30 qubes 64G", b4, 140.0)

    # 5. all qubes at maxmem (64 GiB, 8 qubes with maxmem 4000 MiB), oscillating
    def b5(variant, n):
        rnd = random.Random(15)
        qubes = [(osc(rnd.randint(400, 1200), rnd), 4000) for _ in range(8)]
        return machine(variant, 65536, qubes, n)
    rows += run_case("all at maxmem 64G", b5, 140.0)

    # 6. a qube writing meminfo continuously (alternating 32 MiB every 100 ms) must not postpone
    #    redistribution: qube 2 frees 600 MiB at t=45.05; delay until its target follows
    def b6(variant, n):
        flip = lambda t: (1000 + (100 if (t % 0.2) < 0.1 else 0)) * MiB  # differs on every 100 ms poll
        qubes = [(flip, 4000), (ramp(1400, 45.05, 0.01, -600), 4000)]
        qubes += [(const(700 + 100 * i), 4000) for i in range(4)]
        sim = machine(variant, 16384, qubes, n)
        sim.q2_before = None

        def snap():
            sim.q2_before = sim.ss.dom_dict["2"].last_target
        sim.at(45.0, snap)
        return sim

    def ex6(sim):
        # first mem_set of qube 2 after t=45.05 that lowers its target by > 100 MiB
        n_writer = sum(1 for t, d, v in sim.trace if d == "1")
        for t, d, v in sim.trace:
            if d == "2" and t >= 45.05 and v < sim.q2_before - 100 * MiB:
                return dict(delay_s=round(t - 45.05, 2), writer_target_writes=n_writer)
        return dict(delay_s=None, writer_target_writes=n_writer)
    rows += run_case("busy writer 16G", b6, 75.0, extra=ex6)

    # 7. qube shutdown at t=45 frees its memory; delay until the others get it, and a VM start at t=45.5
    def b7(variant, n):
        rnd = random.Random(17)
        qubes = [(osc(rnd.randint(500, 1000), rnd), 4000) for _ in range(6)]
        qubes.append((const(1800), 4000))
        sim = machine(variant, 16384, qubes, n)
        sim.at(45.0, lambda: sim.vm_stop("7"))

        def start():
            sim.queue.appendleft(("vmstart", "51", 400, 4000, const(300), 5.0, sim.t))
        sim.at(45.5, start)
        return sim

    def ex7(sim):
        t_first = None
        for t, d, v in sim.trace:
            if t >= 45.0 and d not in ("51",):
                t_first = t
                break
        v = [x for x in sim.vmstarts if x["domid"] == "51"]
        return dict(redistribute_delay_s=round(t_first - 45.0, 2) if t_first else None,
                    vm_ok=v[0]["ok"] if v else None, balloon_s=round(v[0]["balloon_s"], 2) if v else None,
                    lock_wait_s=round(v[0]["lock_wait_s"], 3) if v else None)
    rows += run_case("shutdown+start 16G", b7, 75.0, extra=ex7)
    # 8. quiet desktop (no meminfo after start-up): a surplus balance at t=40 opens an interval,
    #    set_mem() for a preloaded disposable at t=41 (then paused), the disposable is killed at t=42.
    #    Freed memory must be handed out within the interval, without a timer polling forever.
    def b8(variant, n):
        qubes = [(ramp(600, 40.0, 0.01, 400), 16000), (const(700), 16000), (const(500), 16000)]
        sim = machine(variant, 16384, qubes, n)
        sim.record_free = True

        def setmem():
            sim.queue.appendleft(("setmem", "3"))
        sim.at(41.0, setmem)
        sim.at(42.0, lambda: sim.vm_stop("3"))
        return sim

    def free_after(sim, t0, limit=200 * MiB):
        for t, free in sim.free_trace:
            if t >= t0 + 0.5 and free < limit:
                return round(t - t0, 2)
        return None

    def ex8(sim):
        late = [f for t, f in sim.free_trace if t > 80.0]
        return dict(freed_assigned_after_s=free_after(sim, 42.0),
                    xen_free_at_end_mib=round(late[-1] / MiB) if late else None,
                    timers=int(sim.stats["timers_started"]))
    rows += run_case("quiet set_mem+kill", b8, 90.0, extra=ex8)

    # 9. quiet desktop: a balance is postponed at t=40.5, then memory is granted for a VM start
    #    at t=41 but the domain is not created (upstream leaves that memory free until the next
    #    meminfo event; the postponed balance must not be blocked by force_refresh_domain_list)
    def b9(variant, n):
        qubes = [(ramp(600, 40.0, 0.01, 400, t_back=40.5, back_dur=0.01), 16000), (const(700), 16000),
                 (const(500), 16000)]
        sim = machine(variant, 16384, qubes, n)
        sim.record_free = True

        def start():
            sim.queue.appendleft(("vmstart", "60", 1000, 4000, const(300), 5.0, sim.t, True))
        sim.at(41.0, start)
        return sim

    def ex9(sim):
        late = [f for t, f in sim.free_trace if t > 80.0]
        return dict(freed_assigned_after_s=free_after(sim, 41.0),
                    xen_free_at_end_mib=round(late[-1] / MiB) if late else None,
                    timers=int(sim.stats["timers_started"]))
    rows += run_case("quiet failed start", b9, 90.0, extra=ex9)

    # 10. new qube (memory 400, maxmem 4000) whose first meminfo arrives inside an interval
    def b10(variant, n):
        rnd = random.Random(31)
        qubes = [(osc(rnd.randint(500, 1000), rnd), 4000) for _ in range(6)]
        sim = machine(variant, 16384, qubes, n)

        def start():
            sim.queue.appendleft(("vmstart", "61", 400, 4000, const(240), 3.0, sim.t))
        sim.at(41.3, start)
        return sim

    def ex10(sim):
        first = None
        for t, d, v in sim.trace:
            if d == "61" and v > 450 * MiB:
                first = t
                break
        v = [x for x in sim.vmstarts if x["domid"] == "61"]
        boot = v[0]["t"] + v[0]["balloon_s"] + 0.3 + 3.0 if v else None
        return dict(expanded_after_first_meminfo_s=round(first - boot, 2) if first and boot else None)
    rows += run_case("new qube in interval", b10, 70.0, extra=ex10)
    json.dump(rows, open(os.environ.get("QMM_RESULTS", "../results") + "/stress.json", "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
