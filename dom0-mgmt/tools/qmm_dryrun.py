#!/usr/bin/python3
# pb-dom0mgmt: READ-ONLY dry run of qmemman's do_balance decision on the live state.
# Uses the installed qubes.qmemman code; never calls mem_set / never writes xenstore or files.
import sys, time
import qubes.qmemman.algo as algo
import qubes.qmemman.systemstate as sst

algo.MIN_PREFMEM = 200 * 1024 * 1024
algo.DOM0_MEM_BOOST = 350 * 1024 * 1024
algo.CACHE_FACTOR = 1.3

ss = sst.SystemState()
ss.init()


def forbidden(*a, **k):
    raise RuntimeError('write attempted')


ss.mem_set = forbidden
for domid in ss.xs.ls('', '/local/domain'):
    if ss.xs.read('', '/local/domain/%s/domid' % domid) is None:
        continue
    ss.add_domain(domid)
    # qmemman's in-memory last_target is 16 MiB above the xenstore value
    if ss.dom_dict[domid].last_target:
        ss.dom_dict[domid].last_target += 16 * 1024 * 1024
    mi = ss.xs.read('', sst.SystemState.get_xs_path(ss, domid, 'meminfo'))
    if mi:
        algo.refresh_meminfo_for_domain(ss.dom_dict[domid], mi)

n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
for i in range(n):
    t0 = time.perf_counter()
    ss.refresh_mem_actual()
    ss.clear_outdated_error_markers()
    xenfree = ss.get_free_xen_mem()
    reqs = algo.balance(xenfree - sst.XEN_FREE_MEM_LEFT, ss.dom_dict)
    sig = ss.is_balance_req_significant(reqs, xenfree)
    t1 = time.perf_counter()
    noop = sum(1 for d, m in reqs if m == ss.dom_dict[d].last_target)
    print('xenfree=%d MiB reqs=%d significant=%s identical_to_last_target=%d decision_cost=%.2f ms' % (
        xenfree >> 20, len(reqs), sig, noop, (t1 - t0) * 1000))
    for d, m in reqs:
        ds = ss.dom_dict[d]
        print('  dom %-4s used=%5d MiB pref=%5d MiB req=%5d MiB last_target=%5d MiB max=%5d MiB delta=%+d KiB' % (
            d, (ds.mem_used or 0) >> 20, algo.pref_mem(ds) >> 20, m >> 20, ds.last_target >> 20,
            (ds.mem_max or 0) >> 20, (m - ds.last_target) >> 10))
