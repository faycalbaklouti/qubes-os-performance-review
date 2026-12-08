# E: random states; compare OLD significance (transfer + |xenfree-50MiB|) with the patch (transfer + |net change|).
from adv_common import *
from qubes.qmemman.domainstate import DomainState
rnd = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 7)
N = int(sys.argv[2]) if len(sys.argv) > 2 else 200000
LEFT = systemstate.XEN_FREE_MEM_LEFT; THR = systemstate.MIN_TOTAL_MEMORY_TRANSFER
ss = systemstate.SystemState()
cnt = dict(both=0, neither=0, old_only=0, new_only=0, urgent=0)
worst = dict(handout=0, deficit=0, xfree=0, transfer=0)
worst_state = None
regimes = dict(enough=0, low=0)
old_only_reg = dict(enough=0, low=0)
for it in range(N):
    total = rnd.choice([8, 16, 32, 64, 128]) * 1024 * MB
    n = rnd.randint(2, 30)
    ss.dom_dict = {}
    assigned = 0
    for i in range(n):
        d = DomainState(str(i))
        d.mem_max = rnd.choice([1500, 2000, 4000, 8000, 16000]) * MB if i else 4096 * MB
        d.mem_used = rnd.randint(150, 3000) * MB if rnd.random() < 0.9 else None
        d.last_target = min(d.mem_max, rnd.randint(300, 6000) * MB)
        r = rnd.random()
        if r < 0.75: d.mem_current = d.last_target                       # settled
        elif r < 0.9: d.mem_current = d.last_target + rnd.randint(1, 600) * MB   # slow donor
        else: d.mem_current = max(100 * MB, d.last_target - rnd.randint(1, 300) * MB)  # has not ballooned up yet
        d.mem_actual = max(d.mem_current, d.last_target)
        d.no_progress = rnd.random() < 0.03
        d.paused = False
        ss.dom_dict[str(i)] = d
        assigned += d.mem_actual
    # Xen free (qmemman view): mostly near the post-balance equilibrium, sometimes a chunk freed/missing
    r = rnd.random()
    eq = int(0.001 * assigned)
    if r < 0.5: xf = LEFT + eq + rnd.randint(-10, 10) * MB
    elif r < 0.8: xf = LEFT + eq + rnd.randint(0, 300) * MB
    elif r < 0.9: xf = LEFT + rnd.randint(0, 8000) * MB
    else: xf = LEFT + rnd.randint(-14, 40) * MB
    # optional: converge first so that the state is a real post-balance state, then perturb one qube
    if rnd.random() < 0.6:
        for _ in range(6):
            for domid, t in algo.balance(xf - LEFT, ss.dom_dict):
                dom = ss.dom_dict[domid]; xf -= t - dom.mem_actual
                dom.mem_actual = dom.mem_current = dom.last_target = t
        k = rnd.choice(list(ss.dom_dict))
        if ss.dom_dict[k].mem_used is not None:
            ss.dom_dict[k].mem_used = max(100 * MB, ss.dom_dict[k].mem_used + rnd.randint(-200, 200) * MB)
        if rnd.random() < 0.3: xf += rnd.randint(-10, 200) * MB
    info = algo.mem_info(xf - LEFT, ss.dom_dict)
    reg = "enough" if info["total_available_mem"] > 0 else "low"
    regimes[reg] += 1
    reqs = algo.balance(xf - LEFT, ss.dom_dict)
    if ss.is_balance_req_urgent(reqs, xf):
        cnt["urgent"] += 1; continue
    T = sum(abs(m - ss.dom_dict[d].last_target) for d, m in reqs)
    net = sum(m - ss.dom_dict[d].last_target for d, m in reqs)
    old = T + abs(xf - LEFT) > THR
    new = ss.is_balance_req_significant(reqs, xf)
    assert new == (T + abs(net) > THR)
    key = "both" if old and new else "neither" if not (old or new) else "old_only" if old else "new_only"
    cnt[key] += 1
    if key == "old_only":
        old_only_reg[reg] += 1
        handout = sum(max(0, m - ss.dom_dict[d].last_target) for d, m in reqs)
        deficit = max([algo.pref_mem(ss.dom_dict[d]) - ss.dom_dict[d].last_target for d, m in reqs
                       if m > ss.dom_dict[d].last_target] + [0])
        if handout > worst["handout"]:
            worst["handout"] = handout; worst_state = (total // MB, n, reg, (xf - LEFT) // MB, T // MB, net // MB)
        worst["deficit"] = max(worst["deficit"], deficit); worst["transfer"] = max(worst["transfer"], T)
        worst["xfree"] = max(worst["xfree"], xf - LEFT)
print("states", N, "regimes", regimes, "counts", cnt, "old_only by regime", old_only_reg)
print("in old-only cases (old code balances, patch skips): max memory a qube would have gained in total %d MiB, max transfer %d MiB, "
      "max deficit below pref of a qube that would gain memory %d MiB, max xenfree-50MiB %d MiB" % (
      worst["handout"] // MB, worst["transfer"] // MB, worst["deficit"] // MB, worst["xfree"] // MB))
print("worst state (total MiB, n, regime, xenfree-50, transfer, net):", worst_state)
