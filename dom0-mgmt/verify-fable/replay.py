# verify-fable: MODEL (not a live test). Trace-driven replay of the meminfo updates recorded in the upstream
# debug log of QubesOS/qubes-issues#11121 (qmemman2.log, R4.3 4.3.53, real hardware) through the UNMODIFIED
# qubes.qmemman algo.balance() + SystemState.is_balance_req_significant(); every qube is assumed to reach
# its target instantly. Variants: skip unchanged targets (patch 0001) and a raised MIN_TOTAL_MEMORY_TRANSFER.
import re, sys, ast
import qubes.qmemman.algo as algo
import qubes.qmemman.systemstate as sst
from qubes.qmemman.domainstate import DomainState
MiB = 1 << 20
algo.MIN_PREFMEM = 200000000; algo.DOM0_MEM_BOOST = 350000000; algo.CACHE_FACTOR = 1.3
START = "00:29:57"
init = None; events = []; real_sig = 0; started = False
for line in open(sys.argv[1], errors="replace"):
    if not started:
        if line[11:19] >= START and "mem_info(xen_free_mem=" in line:
            m = re.search(r"mem_info\(xen_free_mem=(-?\d+), dom_dict=(\{.*\})\)", line)
            init = (int(m.group(1)), ast.literal_eval(m.group(2))); started = True
        continue
    m = re.search(r"refresh_meminfo\(domid=(\d+), untrusted_meminfo_key=b\x27(\d+)\x27\)", line)
    if m: events.append((m.group(1), m.group(2)))
    elif "is_balance_req_significant return True" in line: real_sig += 1
# the first event after "init" belongs to the balance that printed init: keep it (it is applied first)
def build():
    dd = {}
    for domid, s in init[1].items():
        d = DomainState(domid)
        for k, v in s.items():
            setattr(d, k, v)
        dd[domid] = d
    return dd, init[0] + sst.XEN_FREE_MEM_LEFT
def run(thr_mib=150, skip_unchanged=False, pct=None):
    dd, xenfree = build()
    ss = sst.SystemState(); ss.dom_dict = dd
    T = xenfree - sst.XEN_FREE_MEM_LEFT + sum(d.mem_actual for d in dd.values() if d.mem_used is not None)
    old = sst.MIN_TOTAL_MEMORY_TRANSFER
    sst.MIN_TOTAL_MEMORY_TRANSFER = max(thr_mib * MiB, int((pct or 0) * T))
    sig = sets = 0; gross = 0; worst = 0; below_events = 0
    try:
        for domid, val in events:
            if domid not in dd: continue
            algo.refresh_meminfo_for_domain(dd[domid], val)
            reqs = algo.balance(xenfree - sst.XEN_FREE_MEM_LEFT, dd)
            if ss.is_balance_req_significant(reqs, xenfree):
                sig += 1
                for d_id, mem in reqs:
                    d = dd[d_id]
                    if skip_unchanged and mem == d.last_target: continue
                    sets += 1; gross += abs(mem - d.last_target)
                    xenfree -= mem - d.mem_actual
                    d.last_target = d.mem_actual = d.mem_current = mem
            w = max((algo.pref_mem(d) - d.last_target) for d in dd.values() if d.mem_used is not None and not d.paused)
            worst = max(worst, w); below_events += w > 0
    finally:
        thr = sst.MIN_TOTAL_MEMORY_TRANSFER; sst.MIN_TOTAL_MEMORY_TRANSFER = old
    return sig, sets, gross / MiB, worst / MiB, below_events, thr / MiB, T / 2**30
print("real log after %s: %d meminfo events (incl. same-value repeats), %d significant balances" % (START, len(events), real_sig))
for label, kw in (("unmodified (150 MiB)", {}), ("patch 0001 skip-unchanged", dict(skip_unchanged=True)),
                  ("threshold 300 MiB", dict(thr_mib=300)), ("threshold 600 MiB", dict(thr_mib=600)),
                  ("threshold max(150 MiB, 2% of T)", dict(pct=0.02)), ("threshold 1200 MiB", dict(thr_mib=1200))):
    sig, sets, gross, worst, below, thr, T = run(**kw)
    print("%-32s thr=%4.0f MiB T=%.1f GiB: significant %3d, mem-sets %4d, gross target movement %6.0f MiB, worst (pref - target) %+5.0f MiB, events with a qube below pref afterwards: %d" % (
        label, thr, T, sig, sets, gross, worst, below))
