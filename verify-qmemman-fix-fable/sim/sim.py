# qmemman-fix: MODEL, not a live test.
# Discrete-time simulation of Xen + guest balloon drivers + meminfo-writer that drives the REAL
# qubes.qmemman code: SystemState.do_balance()/do_balloon() of a given systemstate.py (upstream
# or patched) run against fake xc/xs objects and a simulated clock; for patched trees the real
# qmemmand.schedule_deferred_balance()/deferred_balance() glue runs with a simulated timer.
# What is modelled (not real): guest balloon speed, meminfo-writer timing, guest memory demand,
# qmemmand processing cost.  Counts come from the real decision code.
import bisect
import collections
import copy
import heapq
import importlib
import logging
import importlib.util
import os
import atexit
import random
import shutil
import sys
import tempfile

MiB = 1 << 20
KiB = 1024
DT = 0.01
HERE = os.path.dirname(os.path.abspath(__file__))


def load(systemstate_path, tree):
    """Import qubes.qmemman with systemstate.py taken from `systemstate_path`."""
    logging.disable(logging.CRITICAL)
    for p in (tree, os.path.join(HERE, "..", "stub")):
        if p not in sys.path:
            sys.path.insert(0, p)
    for m in list(sys.modules):
        if m.startswith("qubes.qmemman.systemstate") or m == "qubes.tools.qmemmand":
            del sys.modules[m]
    import qubes.qmemman.algo as algo  # noqa
    import qubes.config  # noqa
    spec = importlib.util.spec_from_file_location("qubes.qmemman.systemstate", systemstate_path)
    sst = importlib.util.module_from_spec(spec)
    sys.modules["qubes.qmemman.systemstate"] = sst
    spec.loader.exec_module(sst)
    import qubes.qmemman
    qubes.qmemman.systemstate = sst
    qmd = None
    if hasattr(sst, "MIN_SURPLUS_BALANCE_INTERVAL_S"):
        qmd_path = os.path.join(os.path.dirname(systemstate_path), "qmemmand.py")
        spec = importlib.util.spec_from_file_location("qubes.tools.qmemmand", qmd_path)
        qmd = importlib.util.module_from_spec(spec)
        sys.modules["qubes.tools.qmemmand"] = qmd
        spec.loader.exec_module(qmd)
    return algo, sst, qmd, qubes.config


class Guest:
    def __init__(self, domid, mem, mem_max, used_fn=None, hotplug=True, rate=1000 * MiB, boot=0.0):
        self.domid = domid
        self.mem = mem                      # Xen allocation, bytes
        self.target = mem                   # target the guest balloon driver follows (Xen view)
        self.maxmem_xen = mem + MiB
        self.mem_max = mem_max
        self.used_fn = used_fn              # t -> demand in bytes; None: no meminfo-writer
        self.hotplug = hotplug
        self.rate = rate
        self.meminfo = None                 # xenstore memory/meminfo (str, KiB)
        self.prev_used_kib = 0
        self.next_poll = boot + random.random() * 0.1
        self.retry_at = 0.0
        self.backoff = 1.0
        self.paused = False
        self.reported_used = None           # bytes, replay mode
        self.moved = 0                      # gross balloon movement, bytes

    def used_now(self, t):
        if self.used_fn is not None:
            return self.used_fn(t)
        return self.reported_used


class SimXC:
    def __init__(self, sim):
        self.sim = sim

    def physinfo(self):
        return {"total_memory": self.sim.total // KiB, "free_memory": self.sim.free() // KiB}

    def domain_getinfo(self, *args):
        return [{"domid": int(d), "paused": g.paused, "mem_kb": g.mem // KiB}
                for d, g in self.sim.guests.items()]

    def domain_setmaxmem(self, domid, kb):
        g = self.sim.guests.get(str(domid))
        if g:
            g.maxmem_xen = kb * KiB

    def domain_set_target_mem(self, domid, kb):
        pass


class SimXS:
    def __init__(self, sim):
        self.sim = sim

    def read(self, tx, path):
        p = path.split("/")
        g = self.sim.guests.get(p[3])
        if g is None:
            return None
        key = p[-1]
        if key == "target":
            return str(g.target // KiB - 16384).encode()
        if key == "hotplug-max":
            return str(g.mem_max // KiB).encode() if g.hotplug and g.mem_max else None
        if key == "static-max":
            return str(g.mem_max // KiB).encode() if g.mem_max else None
        if key == "meminfo":
            return g.meminfo.encode() if g.meminfo else None
        return None

    def write(self, tx, path, value):
        p = path.split("/")
        g = self.sim.guests.get(p[3])
        if g is None:
            return
        key = p[-1]
        s = self.sim.stats
        if key == "target":
            new = (int(value) + 16384) * KiB
            s["xs_target_writes"] += 1
            s["xs_target_writes_dom"][p[3]] += 1
            if new == g.target:
                s["xs_target_noop"] += 1
            else:
                g.retry_at = 0.0  # balloon thread wakes on a changed target
            g.target = new
        elif key == "static-max":
            s["xs_staticmax_writes"] += 1


class FakeTime:
    def __init__(self, sim):
        self.sim = sim

    def sleep(self, s):
        if self.sim.in_balance:
            self.sim.stats["lock_sleep_s"] += s
        self.sim.advance(s)

    def monotonic(self):
        return self.sim.t

    def time(self):
        return self.sim.t


class SimTimer:
    """Stand-in for threading.Timer inside qmemmand (simulated clock)."""
    sim = None

    def __init__(self, interval, function):
        self.interval = interval
        self.function = function
        self.daemon = False

    def start(self):
        SimTimer.sim.add_timer(SimTimer.sim.t + self.interval, self.function)


class Sim:
    def __init__(self, systemstate_path, tree, total_mib, interval=None, seed=1, proc_cost=0.002,
                 instant=False):
        random.seed(seed)
        self.algo, self.sst, self.qmd, self.config = load(systemstate_path, tree)
        if interval is not None and hasattr(self.sst, "MIN_SURPLUS_BALANCE_INTERVAL_S"):
            self.sst.MIN_SURPLUS_BALANCE_INTERVAL_S = interval
        self.t = 0.0
        self.total = total_mib * MiB
        self.guests = {}
        self.queue = collections.deque()
        self.timers = []
        self.actions = []
        self.seq = 0
        self.proc_cost = proc_cost
        self.instant = instant
        self.in_balance = False
        self.force_refresh = False
        self.known = set()
        self.ss = self.sst.SystemState()
        self.ss.xc = SimXC(self)
        self.ss.xs = SimXS(self)
        self.ss.all_phys_mem = int(self.total * self.sst.MEM_OVERHEAD_FACTOR)
        self.sst.time = FakeTime(self)
        self.tmp = tempfile.mkdtemp(prefix="qmmsim-", dir="/dev/shm")
        atexit.register(shutil.rmtree, self.tmp, True)
        self.config.qmemman_avail_mem_file = os.path.join(self.tmp, "avail")
        if self.qmd is not None:
            SimTimer.sim = self
            self.qmd.system_state = self.ss
            self.qmd.threading.Timer = SimTimer
            self.qmd.time = FakeTime(self)
            self.qmd.deferred_balance_timer = None
            self.qmd.force_refresh_domain_list = False
        self.stats = collections.defaultdict(float)
        self.stats["xs_target_writes_dom"] = collections.Counter()
        self.memset_ctx = "balance"
        self._wrap()
        self.samples = 0
        self.next_sample = 0.0
        self.headroom_min = {}
        self.below = collections.defaultdict(float)        # qube-seconds target < pref - 15 MiB
        self.below_any = collections.defaultdict(float)    # qube-seconds target < pref
        self.pressure = collections.defaultdict(float)     # qube-seconds mem < true demand
        self.pressure_max = 0
        self.free_min = None
        self.avail_err = []
        self.trace = []    # optional (t, domid, target) of every mem_set
        self.vmstarts = []
        self.record_trace = False
        self.lock_intervals = []   # (start, end) of every period qmemmand holds GLOBAL_LOCK

    # ---------- instrumentation of the real code ----------
    def _wrap(self):
        ss = self.ss
        orig_memset, orig_balance, orig_stats = ss.mem_set, ss.do_balance, ss.print_stats
        sim = self

        def mem_set(domid, val):
            prev = ss.dom_dict[domid].last_target
            sim.stats["memset_" + sim.memset_ctx] += 1
            if val == prev:
                sim.stats["memset_noop_" + sim.memset_ctx] += 1
            sim.stats["gross_target_" + sim.memset_ctx] += abs(val - prev) if prev else 0
            if sim.record_trace:
                sim.trace.append((sim.t, domid, val))
            orig_memset(domid, val)
            if sim.instant:
                g = sim.guests[str(domid)]
                g.moved += abs(val - g.mem)
                g.mem = min(val, g.mem + max(0, sim.free())) if val > g.mem else val

        def do_balance():
            sim.stats["balance_calls"] += 1
            sim.in_balance = True
            try:
                orig_balance()
            finally:
                sim.in_balance = False

        def print_stats(xenfree, reqs):
            sim.stats["balances_applied"] += 1
            orig_stats(xenfree, reqs)

        orig_stuck = ss.debug_stuck_balance

        def debug_stuck_balance(*args):
            sim.stats["stuck_balance"] += 1
            orig_stuck(*args)
            sim.stats["no_progress_marks"] = max(sim.stats["no_progress_marks"],
                                                 sum(1 for d in ss.dom_dict.values() if d.no_progress
                                                     and not d.paused))

        ss.mem_set, ss.do_balance, ss.print_stats = mem_set, do_balance, print_stats
        ss.debug_stuck_balance = debug_stuck_balance

    # ---------- world ----------
    def free(self):
        return self.total - sum(g.mem for g in self.guests.values())

    def add_guest(self, g, known=True):
        self.guests[g.domid] = g
        if known:
            self.ss.add_domain(g.domid)
            self.known.add(g.domid)

    def add_timer(self, when, fn):
        self.seq += 1
        heapq.heappush(self.timers, (when, self.seq, fn))

    def at(self, when, fn):
        self.seq += 1
        heapq.heappush(self.actions, (when, self.seq, fn))

    def write_meminfo(self, domid, kib):
        g = self.guests[domid]
        g.meminfo = str(int(kib))
        g.reported_used = int(kib) * KiB
        self.queue.append(("meminfo", domid))

    def step(self, dt):
        self.t += dt
        while self.actions and self.actions[0][0] <= self.t:
            _, _, fn = heapq.heappop(self.actions)
            fn()
        for g in list(self.guests.values()):
            if g.paused:
                continue
            want = min(g.target, g.maxmem_xen)
            demand = g.used_now(self.t)
            if g.mem > want:
                floor = int(demand or 0) + 16 * MiB
                dec = int(min(g.mem - want, g.rate * dt, max(0, g.mem - floor)))
                if self.instant:
                    dec = int(max(0, min(g.mem - want, g.mem - floor)))
                g.mem -= dec
                g.moved += dec
            elif g.mem < want and self.t >= g.retry_at:
                free = self.free()
                inc = int(min(want - g.mem, g.rate * dt if not self.instant else want, max(0, free)))
                if inc <= 0:
                    g.retry_at = self.t + g.backoff
                    g.backoff = min(g.backoff * 2, 32.0)
                else:
                    g.mem += inc
                    g.moved += inc
                    g.backoff = 1.0
            if g.used_fn is not None and self.t >= g.next_poll:
                g.next_poll += 0.1
                used_kib = int(g.used_fn(self.t) // KiB)
                memtotal_kib = (g.mem - 16 * MiB) // KiB
                diff = abs(used_kib - g.prev_used_kib)
                if (diff > 30000 or g.prev_used_kib == 0 or
                        (used_kib > g.prev_used_kib and used_kib / 10 > (memtotal_kib + 12) / 13
                         and diff > 15000)):
                    g.prev_used_kib = used_kib
                    self.write_meminfo(g.domid, used_kib)
        free = self.free()
        self.free_min = free if self.free_min is None else min(self.free_min, free)
        if self.t >= self.next_sample:
            self.next_sample += 0.1
            self.sample(0.1)

    def advance(self, s):
        n = max(1, int(round(s / DT)))
        for _ in range(n):
            self.step(s / n)

    def sample(self, dt):
        for d, g in self.guests.items():
            dom = self.ss.dom_dict.get(d)
            if (dom is None or dom.mem_used is None or dom.paused or not dom.last_target
                    or dom.mem_max is None):
                continue
            pref = self.algo.pref_mem(dom)
            head = dom.last_target - pref
            self.headroom_min[d] = min(self.headroom_min.get(d, head), head)
            if head < 0:
                self.below_any[d] += dt
            if head < -self.sst.MIN_MEM_CHANGE_WHEN_UNDER_PREF:
                self.below[d] += dt
            demand = g.used_now(self.t)
            if demand is not None and g.mem < demand:
                self.pressure[d] += dt
                self.pressure_max = max(self.pressure_max, demand - g.mem)

    def check_avail(self):
        try:
            with open(self.config.qmemman_avail_mem_file) as f:
                written = int(f.read())
        except (OSError, ValueError):
            return
        dd = copy.deepcopy(self.ss.dom_dict)
        for d, dom in dd.items():
            g = self.guests.get(d)
            if g is None:
                continue
            dom.mem_current = g.mem
            dom.mem_actual = max(g.mem, dom.last_target)
        abu = sum(max(0, dom.last_target - dom.mem_current) for dom in dd.values())
        xenfree = int(self.free() * self.sst.MEM_OVERHEAD_FACTOR) - abu
        cur = self.algo.mem_info(xenfree - self.sst.XEN_FREE_MEM_LEFT, dd)["total_available_mem"]
        self.avail_err.append(abs(cur - written))

    # ---------- qmemmand emulation ----------
    def refresh_domain_list(self):
        for d in list(self.guests):
            if d not in self.known:
                self.ss.add_domain(d)
                self.known.add(d)
        for d in list(self.known):
            if d not in self.guests:
                self.ss.del_domain(d)
                self.known.discard(d)

    def after_balance(self):
        if self.qmd is not None:
            with self.qmd.GLOBAL_LOCK:
                self.qmd.schedule_deferred_balance()

    def process(self, ev):
        kind = ev[0]
        self.stats["events_" + kind] += 1
        if kind == "meminfo":
            d = ev[1]
            g = self.guests.get(d)
            if g is None or not g.meminfo:
                return
            if self.force_refresh:
                self.refresh_domain_list()
                self.force_refresh = False
                if self.qmd is not None:
                    self.qmd.force_refresh_domain_list = False
            if d not in self.known:
                return
            self.ss.refresh_meminfo(d, g.meminfo.encode())
            self.after_balance()
        elif kind == "domlist":
            self.refresh_domain_list()
            self.ss.do_balance()
            self.after_balance()
        elif kind == "vmstart":
            self.vm_start(*ev[1:])
        self.advance(self.proc_cost)

    def vm_start(self, domid, mem_mib, mem_max_mib, used_fn, boot_s, t_req=None):
        t0 = self.t
        lock_wait = t0 - t_req if t_req is not None else None
        deferred = getattr(self.ss, "deferred_balance_time", None)
        pending = deferred is not None and deferred > self.t
        need = mem_mib * MiB + 50 * MiB  # + MEM_OVERHEAD_BASE-ish
        self.memset_ctx = "balloon"
        ok = self.ss.do_balloon(need)
        self.memset_ctx = "balance"
        t_ok = self.t
        if ok:
            g = Guest(domid, mem_mib * MiB, mem_max_mib * MiB, used_fn=used_fn, boot=self.t + boot_s)
            g.paused = True
            self.guests[domid] = g   # created by libxl, unknown to qmemman until refresh
            self.advance(0.3)        # libvirt createWithFlags while holding the qmemman lock
            self.force_refresh = True
            if self.qmd is not None:
                self.qmd.force_refresh_domain_list = True
            self.queue.appendleft(("domlist",))

            def unpause():
                g.paused = False
            self.at(self.t + 1.0, unpause)
        self.vmstarts.append(dict(domid=domid, ok=ok, balloon_s=t_ok - t0, t=t0, deferred_pending=pending,
                                  lock_wait_s=lock_wait))

    def vm_stop(self, domid):
        self.guests.pop(domid, None)
        self.queue.append(("domlist",))

    def run(self, until, avail_every=1.0):
        next_avail = self.t + avail_every
        while self.t < until:
            if self.queue:
                ev = self.queue.popleft()
                t0 = self.t
                self.process(ev)
                self.lock_intervals.append((t0, self.t))
                continue
            if self.timers and self.timers[0][0] <= self.t:
                _, _, fn = heapq.heappop(self.timers)
                self.stats["timer_fired"] += 1
                self.in_balance = True
                t0 = self.t
                try:
                    fn()
                finally:
                    self.in_balance = False
                self.lock_intervals.append((t0, self.t))
                continue
            self.step(DT)
            if self.t >= next_avail:
                next_avail += avail_every
                self.check_avail()

    def lock_wait_stats(self, t_from, t_to, probes=20000, seed=99):
        """Wait for GLOBAL_LOCK seen by a request (e.g. qvm-start) arriving at a uniformly random time."""
        iv = [(a, b) for a, b in self.lock_intervals if b > t_from and a < t_to and b > a]
        starts = [a for a, b in iv]
        rnd = random.Random(seed)
        waits = []
        for _ in range(probes):
            t = rnd.uniform(t_from, t_to)
            i = bisect.bisect_right(starts, t) - 1
            waits.append(max(0.0, iv[i][1] - t) if i >= 0 and iv[i][1] > t else 0.0)
        waits.sort()
        busy = sum(min(b, t_to) - max(a, t_from) for a, b in iv)
        return dict(lock_busy_frac=busy / (t_to - t_from), lock_wait_mean_ms=1000 * sum(waits) / len(waits),
                    lock_wait_p95_ms=1000 * waits[int(0.95 * len(waits))], lock_wait_max_ms=1000 * waits[-1])

    def summary(self, span, domids=None):
        s = self.stats
        dd = [d for d in (domids or self.guests) if d in self.headroom_min]
        out = dict(
            span=span,
            events=s["events_meminfo"],
            balances=s["balances_applied"],
            balance_calls=s["balance_calls"],
            memsets=s["memset_balance"],
            memset_noop=s["memset_noop_balance"],
            gross_target_mib=s["gross_target_balance"] / MiB,
            balloon_moved_mib=sum(g.moved for g in self.guests.values()) / MiB,
            xs_target_writes=s["xs_target_writes"],
            lock_sleep_s=s["lock_sleep_s"],
            stuck_balance=s["stuck_balance"],
            no_progress_marks=s["no_progress_marks"],
            timer_fired=s["timer_fired"],
            headroom_min_mib=min((self.headroom_min[d] for d in dd), default=0) / MiB,
            below15_qs=sum(self.below.values()),
            below_any_qs=sum(self.below_any.values()),
            below15_max_qs=max(self.below.values(), default=0),
            pressure_qs=sum(self.pressure.values()),
            pressure_max_mib=self.pressure_max / MiB,
            free_min_mib=(self.free_min or 0) / MiB,
            avail_err_mean_mib=(sum(self.avail_err) / len(self.avail_err) / MiB) if self.avail_err else 0,
            avail_err_max_mib=(max(self.avail_err) / MiB) if self.avail_err else 0,
            vmstarts=self.vmstarts,
        )
        out.update(self.lock_wait_stats(self.t - span, self.t))
        return out
