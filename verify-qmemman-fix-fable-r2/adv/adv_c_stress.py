# C: real threads. watcher thread (meminfo floods, domain list changes), request-handler thread (do_balloon with
# GLOBAL_LOCK held, then force_refresh_domain_list), real threading.Timer.  Interval shortened to 0.5 s.
from adv_common import *
import queue, unittest.mock, traceback
INTERVAL = 0.5
systemstate.MIN_SURPLUS_BALANCE_INTERVAL_S = INTERVAL
systemstate.BALLOON_DELAY = 0.01
seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
DUR = float(sys.argv[2]) if len(sys.argv) > 2 else 15
rnd = random.Random(seed)
doms = [("0", 2048, 1500, 4096)] + [(str(i), 1024, rnd.randint(250, 700), 4000) for i in range(1, 9)]
xen, ss = mkstate(16384, doms)
meminfo = {d: used * 1024 for d, _, used, _ in doms}     # kB
world = threading.Lock()   # protects the fake Xen/xenstore world (not qmemman state)
errors = []
threading.excepthook = lambda a: errors.append("".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))

# --- instrumentation
alive, max_alive, timers_started, timers_ran = [0], [0], [0], [0]
real_timer = threading.Timer
class CT(real_timer):
    def start(self):
        timers_started[0] += 1; alive[0] += 1; max_alive[0] = max(max_alive[0], alive[0]); super().start()
    def run(self):
        try:
            super().run()
        finally:
            timers_ran[0] += 1; alive[0] -= 1
qmemmand.threading.Timer = CT
in_bal, bal_by = [False], {}
applied = [0]
orig_bal, orig_stats = ss.do_balance, ss.print_stats
def do_balance():
    assert qmemmand.GLOBAL_LOCK.locked(), "do_balance without GLOBAL_LOCK"
    assert not in_bal[0], "re-entrant do_balance"
    in_bal[0] = True
    try:
        name = threading.current_thread().name.split("-")[0]
        bal_by[name] = bal_by.get(name, 0) + 1
        orig_bal()
    finally:
        in_bal[0] = False
def print_stats(x, r):
    applied[0] += 1; orig_stats(x, r)
ss.do_balance, ss.print_stats = do_balance, print_stats

# --- fake xenstore handle of XSWatcher
class Handle:
    def ls(self, t, path):
        with world: return list(xen.mem.keys())
    def read(self, t, path):
        p = path.split("/")
        with world:
            if p[3] not in xen.mem: return None
            if p[-1] == "domid": return p[3].encode()
            v = meminfo.get(p[3])
            return str(v).encode() if v else None
    def watch(self, *a): pass
    def unwatch(self, *a): pass
w = qmemmand.XSWatcher.__new__(qmemmand.XSWatcher)
class L:
    def debug(self, *a, **k): pass
    info = warning = debug
    def exception(self, msg, *a):
        errors.append("WATCHER-LOGGED: " + (msg % a if a else msg) + "\n" + traceback.format_exc())
w.log = L(); w.handle = Handle()
w.watch_token_dict = {d[0]: None for d in doms}
events = queue.Queue()
stop = threading.Event()
stats = dict(meminfo=0, domlist=0, balloon_ok=0, balloon_fail=0, started=0, removed=0)

def watcher():
    while not stop.is_set() or not events.empty():
        try:
            ev = events.get(timeout=0.05)
        except queue.Empty:
            continue
        try:
            if ev[0] == "meminfo":
                stats["meminfo"] += 1; w.meminfo_changed(ev[1])
            else:
                stats["domlist"] += 1; w.domain_list_changed(False)
        except Exception:
            errors.append(traceback.format_exc())

def guests():
    r = random.Random(seed + 1)
    while not stop.is_set():
        with world:
            ds = [d for d in xen.mem if d in meminfo]
        d = r.choice(ds)
        with world:
            if d in meminfo:
                mode = r.random()
                cur = meminfo[d]
                if mode < 0.6:   new = max(150000, cur + r.randint(-120000, 120000))
                elif mode < 0.8: new = cur + r.randint(200000, 600000)      # fast grower
                else:            new = max(150000, cur - r.randint(200000, 600000))
                meminfo[d] = min(new, int(os.environ.get("CAPKB", 3000000)))
        events.put(("meminfo", d))
        time.sleep(r.choice([0, 0.001, 0.005, 0.02, 0.1]))

def handler():
    r = random.Random(seed + 2)
    nxt = 100
    while not stop.is_set():
        time.sleep(r.uniform(0.1, 0.8))
        qmemmand.GLOBAL_LOCK.acquire()
        try:
            size = r.randint(200, 900) * MB
            ok = ss.do_balloon(size)
            if ok:
                stats["balloon_ok"] += 1
                if r.random() < 0.7:               # VM really starts
                    d = str(nxt); nxt += 1
                    with world:
                        free = xen.total_mem - sum(xen.mem.values())
                        if free > size:
                            xen.add_domain(d, size - 60 * MB, 4000 * MB); stats["started"] += 1
                            if r.random() < 0.7: meminfo[d] = 200000
                    events.put(("domlist",))
            else:
                stats["balloon_fail"] += 1
            time.sleep(r.uniform(0, 0.15))         # qubesd keeps the socket open
            qmemmand.force_refresh_domain_list = True
        except Exception:
            errors.append(traceback.format_exc())
        finally:
            qmemmand.GLOBAL_LOCK.release()
        if r.random() < 0.4:
            with world:
                victims = [d for d in xen.mem if int(d) >= 100]
                if victims:
                    v = r.choice(victims); del xen.mem[v]; xen.mem_max.pop(v, None); meminfo.pop(v, None); stats["removed"] += 1
            events.put(("domlist",))

with qmemmand.GLOBAL_LOCK:
    ss.do_balance()
ths = [threading.Thread(target=f, name=n) for f, n in ((watcher, "watcher"), (guests, "guests"), (handler, "handler"))]
t0 = time.monotonic()
for t in ths: t.start()
minfree = [1 << 60]
while time.monotonic() - t0 < DUR:
    time.sleep(0.01)
    with world:
        minfree[0] = min(minfree[0], xen.total_mem - sum(xen.mem.values()))
stop.set()
for t in ths:
    t.join(timeout=20)
hung = [t.name for t in ths if t.is_alive()]
# quiescence: one last meminfo event clears force_refresh (as in production), then nothing
with world: d0 = "0"
w.meminfo_changed(d0)
deadline = time.monotonic() + 6 * INTERVAL + 3
while time.monotonic() < deadline and (qmemmand.deferred_balance_timer is not None or ss.deferred_balance_time is not None):
    time.sleep(0.05)
settle = time.monotonic() - (deadline - 6 * INTERVAL - 3)
with qmemmand.GLOBAL_LOCK:
    pend = pending_request(ss)
    under = [(d, (algo.pref_mem(x) - x.last_target) // MB) for d, x in ss.dom_dict.items()
             if x.mem_used is not None and 0 < x.last_target < algo.pref_mem(x) - 16 * MB and not x.no_progress]
    tot_avail = algo.mem_info(ss.get_free_xen_mem() - systemstate.XEN_FREE_MEM_LEFT, ss.dom_dict)["total_available_mem"] // MB
print("seed %d dur %.0fs: events %s; do_balance calls by thread %s; applied %d; timers started %d ran %d max alive %d; "
      "min Xen free %d MiB" % (seed, DUR, stats, bal_by, applied[0], timers_started[0], timers_ran[0], max_alive[0], minfree[0] // MB))
print("   hung threads: %s; exceptions: %d; after quiescence (%.2fs): timer %s deferred %s pending(urgent,significant,MiB) %s; "
      "qubes >16 MiB below pref: %s; total_available %d MiB; lock free: %s" % (hung, len(errors), settle, qmemmand.deferred_balance_timer,
      ss.deferred_balance_time, pend, under, tot_avail, not qmemmand.GLOBAL_LOCK.locked()))
for e in errors[:3]: print(e)
if pend[1] or pend[0]:
    for d, x in sorted(ss.dom_dict.items()):
        print("    dom", d, "used", x.mem_used and x.mem_used // MB, "pref", x.mem_used and algo.pref_mem(x) // MB, "last_target", x.last_target // MB,
              "cur", x.mem_current and x.mem_current // MB, "max", x.mem_max and x.mem_max // MB, "np" if x.no_progress else "", "slow" if x.slow_memset_react else "")
    for i in range(4):
        with qmemmand.GLOBAL_LOCK:
            a0 = applied[0]; ss.do_balance(); print("    extra do_balance #%d applied=%s deferred=%s pending=%s" % (i, applied[0] - a0, ss.deferred_balance_time, pending_request(ss)))
sys.stdout.flush(); os._exit(0)
