#!/usr/bin/env python3
import importlib.util
import logging
import random
import sys
import types

MIB = 1024 * 1024
N = int(sys.argv[1])
SEED = int(sys.argv[2])
base_dir = sys.argv[3]
extra = [tuple(a.split("=", 1)) for a in sys.argv[4:]]

for name in ("xen", "xen.lowlevel", "xen.lowlevel.xc", "xen.lowlevel.xs", "qubes", "qubes.config", "qubes.qmemman"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["xen"].lowlevel = sys.modules["xen.lowlevel"]
sys.modules["xen.lowlevel"].xc = sys.modules["xen.lowlevel.xc"]
sys.modules["xen.lowlevel"].xs = sys.modules["xen.lowlevel.xs"]
sys.modules["xen.lowlevel.xc"].xc = object
sys.modules["xen.lowlevel.xc"].Error = Exception
sys.modules["xen.lowlevel.xs"].xs = object
sys.modules["qubes"].__path__ = []
sys.modules["qubes.qmemman"].__path__ = []
sys.modules["qubes"].config = sys.modules["qubes.config"]
sys.modules["qubes"].qmemman = sys.modules["qubes.qmemman"]
sys.modules["qubes.config"].qmemman_avail_mem_file = "/nonexistent/avail"


def mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


algo = mod("qubes.qmemman.algo", base_dir + "/algo.py")
ds = mod("qubes.qmemman.domainstate", base_dir + "/domainstate.py")
sys.modules["qubes.qmemman"].algo = algo
sys.modules["qubes.qmemman"].domainstate = ds
logging.getLogger("qmemman").setLevel(logging.CRITICAL)
quiet = logging.getLogger("fuzz.quiet")
quiet.setLevel(logging.CRITICAL)
clock = {"now": 1000.0}


class Applied(Exception):
    pass


class Driver:
    def __init__(self, label, path):
        self.label = label
        module = mod("ss_" + label, path)
        module.time = types.SimpleNamespace(monotonic=lambda: clock["now"], sleep=lambda s: None)
        st = module.SystemState()
        st.log = quiet
        st.refresh_mem_actual = lambda domid_list=None: None
        st.get_free_xen_mem = lambda: self.xenfree
        st.update_avail_mem_file = lambda xenfree: None
        st.print_stats = self.applied
        st.clear_outdated_error_markers = lambda: None
        self.st = st
        self.has_max = hasattr(st, "last_balance_max")
        self.xenfree = 0
        self.reqs = None

    def applied(self, xenfree, memset_reqs):
        self.reqs = list(memset_reqs)
        raise Applied()

    def run(self, state):
        st = self.st
        doms = {}
        for domid, v in state["doms"].items():
            d = ds.DomainState(domid)
            d.__dict__.update(v)
            doms[domid] = d
        st.dom_dict = doms
        st.last_balance_time = state["last_time"]
        st.deferred_balance_time = state["deferred"]
        st.last_balance_used = dict(state["last_used"])
        if self.has_max:
            st.last_balance_max = dict(state["last_max"])
        self.xenfree = state["xenfree"]
        self.reqs = None
        try:
            st.do_balance()
            applied = False
        except Applied:
            applied = True
        return (applied, tuple(self.reqs) if self.reqs is not None else None, st.deferred_balance_time, st.last_balance_time,
                tuple(sorted(st.last_balance_max.items())) if self.has_max and applied else None)


def state_of(rnd):
    n = rnd.randint(2, 9)
    doms = {}
    last_used, last_max = {}, {}
    for k in range(n):
        domid = str(k) if k == 0 else str(rnd.randint(1, 400) * 10 + k)
        mem_max = 4096 * MIB if k == 0 else rnd.choice([144, 300, 400, 1000, 1500, 2000, 4000, 8000]) * MIB
        if k and rnd.random() < 0.15:
            mem_max = rnd.randint(150, 9000) * MIB
        if rnd.random() < 0.03:
            mem_max = 32405 * MIB
        r = rnd.random()
        if r < 0.10:
            used = None
        elif r < 0.75:
            used = rnd.randint(40, max(60, int(mem_max / MIB * 0.6))) * MIB
        elif r < 0.95:
            used = rnd.randint(40, max(60, int(mem_max / MIB * 1.2))) * MIB
        else:
            used = rnd.randint(1, 40000) * MIB
        r = rnd.random()
        if r < 0.04:
            target = 0
        elif r < 0.34:
            target = mem_max
        elif r < 0.40:
            target = mem_max - rnd.randint(1, 60) * MIB
        elif r < 0.95:
            target = rnd.randint(150, max(151, int(mem_max / MIB))) * MIB
        else:
            target = mem_max + rnd.randint(1, 500) * MIB
        cur = max(0, target + rnd.choice([0, 0, 0, -1, 1]) * rnd.randint(0, 300) * MIB)
        doms[domid] = {"mem_current": cur, "mem_actual": max(cur, target), "mem_max": mem_max if rnd.random() > 0.01 else None,
                       "mem_used": used, "last_target": target, "use_hotplug": rnd.random() < 0.8,
                       "no_progress": rnd.random() < 0.05, "slow_memset_react": rnd.random() < 0.05, "paused": rnd.random() < 0.08}
        if used is not None and rnd.random() < 0.9:
            last_used[domid] = max(MIB, used + rnd.choice([0, 0, 0, -1, 1]) * rnd.randint(0, 700) * MIB)
        r = rnd.random()
        if doms[domid]["mem_max"] is not None and r < 0.88:
            if r < 0.50:
                last_max[domid] = mem_max
            elif r < 0.72:
                last_max[domid] = max(MIB, mem_max - rnd.randint(1, int(mem_max / MIB)) * MIB)
            elif r < 0.80:
                last_max[domid] = target if target else mem_max
            else:
                last_max[domid] = mem_max + rnd.randint(1, 6000) * MIB
    if rnd.random() < 0.05:
        last_used["9999"] = 300 * MIB
        last_max["9999"] = 4000 * MIB
    r = rnd.random()
    if r < 0.75:
        xenfree = rnd.randint(40, 400) * MIB + rnd.randint(0, MIB)
    elif r < 0.9:
        xenfree = rnd.randint(0, 30000) * MIB
    else:
        xenfree = rnd.randint(0, 60) * MIB
    r = rnd.random()
    last_time = None if r < 0.04 else clock["now"] - (rnd.random() * 5.0 if r < 0.8 else rnd.random() * 12.0)
    deferred = None if rnd.random() < 0.5 or last_time is None else last_time + 5
    return {"doms": doms, "last_used": last_used, "last_max": last_max, "xenfree": xenfree, "last_time": last_time, "deferred": deferred}


def main():
    drivers = [Driver(label, path) for label, path in extra]
    rnd = random.Random(SEED)
    count = {}
    diffs = {}
    errors = {}
    shown = 0
    rule = {"raised_any": 0, "raised_and_target_above": 0, "low_path": 0, "paused_raised": 0, "request_over_max": 0}
    for i in range(N):
        state = state_of(rnd)
        out = {}
        for d in drivers:
            try:
                out[d.label] = d.run(state)
            except Exception as exc:
                out[d.label] = ("ERROR", type(exc).__name__)
                errors[d.label] = errors.get(d.label, 0) + 1
        doms = state["doms"]
        raised = [k for k, v in doms.items() if v["mem_max"] is not None and k in state["last_max"] and v["mem_max"] > state["last_max"][k]]
        if raised:
            rule["raised_any"] += 1
            if any(doms[k]["paused"] for k in raised):
                rule["paused_raised"] += 1
        ref = out[drivers[-1].label]
        if ref[0] is True and ref[1] is not None:
            reqs = dict(ref[1])
            if any(reqs.get(k, 0) > state["last_max"][k] for k in raised):
                rule["raised_and_target_above"] += 1
            if any(doms[k]["mem_max"] is not None and v > doms[k]["mem_max"] for k, v in reqs.items()):
                rule["request_over_max"] += 1
        key = tuple("applied" if out[d.label][0] is True else ("error" if out[d.label][0] == "ERROR" else "not applied") for d in drivers)
        count[key] = count.get(key, 0) + 1
        for a in range(len(drivers)):
            for b in range(a + 1, len(drivers)):
                la, lb = drivers[a].label, drivers[b].label
                if out[la] != out[lb]:
                    diffs[(la, lb)] = diffs.get((la, lb), 0) + 1
                    if (la, lb) == (drivers[-2].label, drivers[-1].label) and shown < 5:
                        shown += 1
                        print("DIFF %s/%s state %d: %s vs %s | raised %s | %s" % (la, lb, i, out[la][:1], out[lb][:1], raised, state))
    print("states %d, seed %d | versions: %s" % (N, SEED, [d.label for d in drivers]))
    print("outcomes (%s): %s" % (", ".join(d.label for d in drivers), {" / ".join(k): v for k, v in sorted(count.items(), key=lambda kv: -kv[1])}))
    print("states with a maximum above the recorded one: %d (a paused domain among them: %d) | states in which the applied request gives a domain more than its recorded maximum: %d | requests above a domain's current maximum: %d" % (
        rule["raised_any"], rule["paused_raised"], rule["raised_and_target_above"], rule["request_over_max"]))
    for a in range(len(drivers)):
        for b in range(a + 1, len(drivers)):
            la, lb = drivers[a].label, drivers[b].label
            print("%s against %s: states with any difference (applied or not, the request, the deferred time, the balance time, the recorded maxima): %d" % (la, lb, diffs.get((la, lb), 0)))
    print("errors: %s" % errors)


main()
