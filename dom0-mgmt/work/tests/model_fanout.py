# pb-dom0mgmt: STANDALONE MODEL (not a live test) of qmemman's per-event fan-out, driving the
# unmodified qubes.qmemman.algo.balance() and SystemState.is_balance_req_significant().
# One busy qube's used memory alternates +DELTA/-DELTA on every meminfo event; every qube is
# assumed to reach the target it is given immediately (best case for qmemman).
import random
import qubes.qmemman.algo as algo
import qubes.qmemman.systemstate as sst
from qubes.qmemman.domainstate import DomainState

MiB = 1 << 20


def build(n_qubes, ram_mib, seed=1):
    rnd = random.Random(seed)
    dd = {}
    d0 = DomainState('0'); d0.mem_max = 4096 * MiB; d0.mem_used = 1400 * MiB
    dd['0'] = d0
    for i in range(1, n_qubes + 1):
        d = DomainState(str(i)); d.mem_max = 4000 * MiB
        d.mem_used = rnd.randint(350, 1200) * MiB
        dd[str(i)] = d
    avail = (ram_mib - 600) * MiB  # minus Xen + non-balanced service qubes (sys-net/sys-usb)
    for d in dd.values():
        d.last_target = d.mem_actual = d.mem_current = 400 * MiB
    xen_free = avail - sum(d.mem_actual for d in dd.values())
    return dd, xen_free


def settle(dd, xen_free, rounds=20):
    for _ in range(rounds):
        reqs = algo.balance(xen_free - sst.XEN_FREE_MEM_LEFT, dd)
        for domid, mem in reqs:
            d = dd[domid]
            xen_free -= mem - d.mem_actual
            d.last_target = d.mem_actual = d.mem_current = mem
    return xen_free


def run(n_qubes, ram_mib, delta_mib, events=200, skip_unchanged=False):
    dd, xen_free = build(n_qubes, ram_mib)
    xen_free = settle(dd, xen_free)
    total = sum(d.mem_actual for d in dd.values()) + xen_free
    prefs = sum(algo.pref_mem(d) for d in dd.values())
    ss = sst.SystemState(); ss.dom_dict = dd
    sig = writes = noop = 0
    gross = 0
    busy = dd['1']
    for ev in range(events):
        busy.mem_used += (delta_mib if ev % 2 == 0 else -delta_mib) * MiB
        reqs = algo.balance(xen_free - sst.XEN_FREE_MEM_LEFT, dd)
        if not ss.is_balance_req_significant(reqs, xen_free):
            continue
        sig += 1
        for domid, mem in reqs:
            d = dd[domid]
            if mem == d.last_target:
                noop += 1
                if skip_unchanged:
                    continue
            writes += 1
            gross += abs(mem - d.last_target)
            xen_free -= mem - d.mem_actual
            d.last_target = d.mem_actual = d.mem_current = mem
    capped = sum(1 for d in dd.values() if d.last_target >= d.mem_max)
    return dict(tp=total / prefs, sig=sig, writes=writes, noop=noop, gross=gross / MiB,
                capped=capped, n=len(dd))


if __name__ == '__main__':
    E = 200
    print('MODEL: one busy qube, used memory +/-DELTA on each of %d meminfo events; maxmem 4000 MiB' % E)
    for ram in (16384, 32768, 65536):
        for n in (6, 10, 16):
            for delta in (35, 60):
                r = run(n, ram, delta, E)
                print('RAM %3d GiB, %2d balanced qubes + dom0, delta %2d MiB: total/sum(pref)=%.2f '
                      'capped=%2d/%2d | significant %3d/%d | target writes %.1f/event (%.0f%% unchanged) | '
                      'ballooning %4.0f MiB/event' % (
                          ram // 1024, n, delta, r['tp'], r['capped'], r['n'], r['sig'], E,
                          r['writes'] / E, 100.0 * r['noop'] / max(1, r['writes']), r['gross'] / E))


def run_threshold(n_qubes, ram_mib, delta_mib, thr_mib, events=200):
    old = sst.MIN_TOTAL_MEMORY_TRANSFER
    sst.MIN_TOTAL_MEMORY_TRANSFER = thr_mib * MiB
    try:
        dd, xen_free = build(n_qubes, ram_mib)
        xen_free = settle(dd, xen_free)
        ss = sst.SystemState(); ss.dom_dict = dd
        sig = 0; gross = 0; worst_below_pref = 0
        busy = dd['1']
        for ev in range(events):
            busy.mem_used += (delta_mib if ev % 2 == 0 else -delta_mib) * MiB
            reqs = algo.balance(xen_free - sst.XEN_FREE_MEM_LEFT, dd)
            if ss.is_balance_req_significant(reqs, xen_free):
                sig += 1
                for domid, mem in reqs:
                    d = dd[domid]
                    gross += abs(mem - d.last_target)
                    xen_free -= mem - d.mem_actual
                    d.last_target = d.mem_actual = d.mem_current = mem
            for d in dd.values():
                worst_below_pref = max(worst_below_pref, algo.pref_mem(d) - d.last_target)
        return sig, gross / MiB, worst_below_pref / MiB
    finally:
        sst.MIN_TOTAL_MEMORY_TRANSFER = old


if __name__ == '__main__':
    print()
    print('MODEL: same scenario, MIN_TOTAL_MEMORY_TRANSFER varied (150 MiB = current)')
    for ram, n in ((16384, 6), (32768, 10), (32768, 16), (65536, 16)):
        for thr in (150, 300, 600, 1200):
            sig, g, wb = run_threshold(n, ram, 60, thr)
            print('RAM %2d GiB, %2d qubes, delta 60 MiB, threshold %4d MiB: significant %3d/200, '
                  'ballooning %4.0f MiB/event, worst (pref - target) seen %+5.0f MiB' % (
                      ram // 1024, n, thr, sig, g / 200, wb))


def replay(seq_kib, n_qubes, ram_mib, thr_mib):
    old = sst.MIN_TOTAL_MEMORY_TRANSFER
    sst.MIN_TOTAL_MEMORY_TRANSFER = thr_mib * MiB
    try:
        dd, xen_free = build(n_qubes, ram_mib)
        busy = dd['1']; busy.mem_max = 8000 * MiB; busy.mem_used = seq_kib[0] * 1024
        xen_free = settle(dd, xen_free)
        ss = sst.SystemState(); ss.dom_dict = dd
        sig = 0; gross = 0; busy_gross = 0; worst = 0
        for v in seq_kib[1:]:
            busy.mem_used = v * 1024
            reqs = algo.balance(xen_free - sst.XEN_FREE_MEM_LEFT, dd)
            if ss.is_balance_req_significant(reqs, xen_free):
                sig += 1
                for domid, mem in reqs:
                    d = dd[domid]
                    gross += abs(mem - d.last_target)
                    if domid == '1':
                        busy_gross += abs(mem - d.last_target)
                    xen_free -= mem - d.mem_actual
                    d.last_target = d.mem_actual = d.mem_current = mem
            worst = max(worst, max(algo.pref_mem(d) - d.last_target for d in dd.values()))
        return sig, gross / MiB, busy_gross / MiB, worst / MiB, len(seq_kib) - 1
    finally:
        sst.MIN_TOTAL_MEMORY_TRANSFER = old


if __name__ == '__main__':
    import sys
    seq = [int(x) for x in open(sys.argv[1])] if len(sys.argv) > 1 else None
    if seq:
        print()
        print('MODEL REPLAY of the real-hardware meminfo trace (110 updates in 120 s) of one busy qube')
        for ram, n in ((24576, 6), (32768, 8)):
            for thr in (150, 300, 600):
                sig, g, bg, wb, ev = replay(seq, n, ram, thr)
                print('RAM %2d GiB, %d qubes, threshold %3d MiB: significant %3d/%d, system ballooning %5.0f MiB '
                      '(busy qube %5.0f MiB) per 120 s, worst (pref - target) %+4.0f MiB' % (
                          ram // 1024, n, thr, sig, ev, g, bg, wb))
