# verify-fable: MODEL. Replay of the report s real-hardware meminfo sequence (rh-meminfo-seq.txt, 110 values, 120 s)
# with a configuration matched to what the trace implies (target/pref = 1.05, busy qube = ~10 % of sum(pref)).
import sys
import qubes.qmemman.algo as algo
import qubes.qmemman.systemstate as sst
from qubes.qmemman.domainstate import DomainState
MiB = 1 << 20; KiB = 1024
seq = [int(x) * KiB for x in open(sys.argv[1])]
def run(share, tp, n_other=12, thr=150):
    dd = {}
    b = DomainState("1"); b.mem_max = 64000 * MiB; b.mem_used = seq[0]; dd["1"] = b
    P = 1.3 * seq[0] / share
    for i in range(n_other):
        d = DomainState(str(i + 2)); d.mem_max = 64000 * MiB; d.mem_used = int((P - 1.3 * seq[0]) / n_other / 1.3); dd[d.domid] = d
    T = tp * P
    for d in dd.values(): d.last_target = d.mem_actual = d.mem_current = algo.pref_mem(d)
    xenfree = int(T - sum(d.mem_actual for d in dd.values())) + sst.XEN_FREE_MEM_LEFT
    ss = sst.SystemState(); ss.dom_dict = dd
    old = sst.MIN_TOTAL_MEMORY_TRANSFER; sst.MIN_TOTAL_MEMORY_TRANSFER = thr * MiB
    for _ in range(5):
        for domid, mem in algo.balance(xenfree - sst.XEN_FREE_MEM_LEFT, dd):
            d = dd[domid]; xenfree -= mem - d.mem_actual; d.last_target = d.mem_actual = d.mem_current = mem
    resid = (xenfree - sst.XEN_FREE_MEM_LEFT) / MiB
    sig = 0; own = []; under = 0
    for v in seq[1:]:
        b.mem_used = v
        reqs = algo.balance(xenfree - sst.XEN_FREE_MEM_LEFT, dd)
        if 0 < b.last_target < algo.pref_mem(b): under += 1
        if ss.is_balance_req_significant(reqs, xenfree):
            sig += 1
            for domid, mem in reqs:
                d = dd[domid]
                if domid == "1": own.append(abs(mem - d.last_target) / MiB)
                xenfree -= mem - d.mem_actual; d.last_target = d.mem_actual = d.mem_current = mem
    sst.MIN_TOTAL_MEMORY_TRANSFER = old
    return T / 2**30, resid, sig, len(seq) - 1, sum(own) / max(1, len(own)), under
print("real hardware (report): 109 of 110 own meminfo updates were followed by a target change, mean |d target| 60.7 MiB")
for label, share, tp in (("matched: share 10.4 %, T/P 1.053", 0.104, 1.053), ("same T/P, small machine: share 45 %", 0.45, 1.053),
                         ("share 10.4 %, T/P 1.02", 0.104, 1.02), ("share 10.4 %, T/P 1.00", 0.104, 1.0)):
    T, resid, sig, n, mean_own, under = run(share, tp)
    print("%-36s T=%5.1f GiB, steady xenfree-50MiB = %3.0f MiB (0.001*T = %3.0f): significant %3d/%d, mean own |d target| %4.1f MiB, updates arriving with busy qube below pref: %d" % (
        label, T, resid, T * 1.024, sig, n, mean_own, under))
T, resid, sig, n, mean_own, under = run(0.104, 1.053, thr=1500)
print("matched config with threshold 2%% of T (1500 MiB): significant %d/%d (below-pref arrivals %d)" % (sig, n, under))
