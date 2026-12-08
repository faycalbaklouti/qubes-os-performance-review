# verify-fable: MODEL (not a live test). Same trace-driven replay as replay.py, testing two time-based designs:
#  A) rate limit: at most one surplus-only rebalance every N s (under-pref and low-xenfree fast paths untouched)
#  B) hold: pref is computed from max(used) over the last L s (decreases are lazy, increases immediate; memory conserved)
import re, sys, ast, collections
import qubes.qmemman.algo as algo
import qubes.qmemman.systemstate as sst
from qubes.qmemman.domainstate import DomainState
MiB = 1 << 20
algo.MIN_PREFMEM = 200000000; algo.DOM0_MEM_BOOST = 350000000; algo.CACHE_FACTOR = 1.3
START = "00:29:57"
init = None; events = []; started = False
for line in open(sys.argv[1], errors="replace"):
    if not started:
        if line[11:19] >= START and "mem_info(xen_free_mem=" in line:
            m = re.search(r"mem_info\(xen_free_mem=(-?\d+), dom_dict=(\{.*\})\)", line)
            init = (int(m.group(1)), ast.literal_eval(m.group(2))); started = True
        continue
    m = re.search(r"(\d\d):(\d\d):(\d\d),(\d{3}) .*refresh_meminfo\(domid=(\d+), untrusted_meminfo_key=b\x27(\d+)\x27\)", line)
    if m: events.append((int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000.0, m.group(5), int(m.group(6)) * 1024))
def fast_path(ss, reqs, xenfree):
    if sst.XEN_FREE_MEM_LEFT - xenfree > sst.MIN_MEM_CHANGE_WHEN_UNDER_PREF: return True
    for domid, mem in reqs:
        d = ss.dom_dict[domid]
        if 0 < d.last_target < algo.pref_mem(d) and mem - d.last_target > sst.MIN_MEM_CHANGE_WHEN_UNDER_PREF: return True
    return False
def run(min_interval=0.0, hold=0.0):
    dd = {}
    for domid, s in init[1].items():
        d = DomainState(domid)
        for k, v in s.items(): setattr(d, k, v)
        dd[domid] = d
    xenfree = init[0] + sst.XEN_FREE_MEM_LEFT
    ss = sst.SystemState(); ss.dom_dict = dd
    true_used = {k: d.mem_used for k, d in dd.items()}
    hist = collections.defaultdict(collections.deque)
    sig = 0; gross = 0; worst = 0; last_surplus = -1e9; held = 0; n = 0
    for ts, domid, val in events:
        if domid not in dd: continue
        true_used[domid] = val
        if hold:
            h = hist[domid]; h.append((ts, val))
        # expire the hold windows of all domains (a real implementation needs a timer for this; here only on events)
        for k, h in hist.items():
            while h and h[0][0] < ts - hold: h.popleft()
            dd[k].mem_used = max(v for _, v in h) if h else true_used[k]
        if not hold: dd[domid].mem_used = val
        reqs = algo.balance(xenfree - sst.XEN_FREE_MEM_LEFT, dd)
        if ss.is_balance_req_significant(reqs, xenfree):
            if not fast_path(ss, reqs, xenfree):
                if ts - last_surplus < min_interval: reqs = None
                else: last_surplus = ts
            if reqs is not None:
                sig += 1
                for d_id, mem in reqs:
                    d = dd[d_id]; gross += abs(mem - d.last_target)
                    xenfree -= mem - d.mem_actual
                    d.last_target = d.mem_actual = d.mem_current = mem
        for k, d in dd.items():
            if d.mem_used is None or d.paused: continue
            tp = int(max(min(true_used[k] * 1.3 + (350000000 if k == "0" else 0), d.mem_max), 0 if k == "0" else 200000000))
            worst = max(worst, tp - d.last_target)
        held += sum((dd[k].mem_used - true_used[k]) for k in dd if dd[k].mem_used is not None); n += 1
    return sig, gross / MiB, worst / MiB, held / max(1, n) / MiB
span = events[-1][0] - events[0][0]
print("replay span %.0f s, %d meminfo events" % (span, len(events)))
for label, kw in (("unmodified", {}), ("A rate limit 1 s", dict(min_interval=1)), ("A rate limit 3 s", dict(min_interval=3)), ("A rate limit 10 s", dict(min_interval=10)),
                  ("B hold 3 s", dict(hold=3)), ("B hold 5 s", dict(hold=5)), ("B hold 10 s", dict(hold=10)), ("B hold 30 s", dict(hold=30))):
    sig, gross, worst, held = run(**kw)
    print("%-18s rebalances %3d (%.2f/s), gross target movement %6.0f MiB (%4.0f MiB/s), worst (true pref - target) %+5.0f MiB, mean used over-statement by the hold %4.0f MiB" % (
        label, sig, sig / span, gross, gross / span, worst, held))
