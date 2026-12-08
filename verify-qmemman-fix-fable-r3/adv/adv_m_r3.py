# round 3: (M1/M2) retry behaviour of the timer, (M3) qmemmand restart with existing domains and series commit 2,
# (K3) existing upstream behaviour with a 400-digit meminfo vs series commit 5, satisfiable request.
from r2common import *
name = os.path.basename(TREE)
class Xen2(FakeXen):
    def __init__(self, *a, **k):
        FakeXen.__init__(self, *a, **k); self.setmax = []
    def domain_setmaxmem(self, domid, kb): self.setmax.append((str(domid), kb))
    def read(self, _t, path):
        domid, key = path.split("/")[3], path.split("/")[-1]
        if key == "target" and domid in self.xstarget: return str(self.xstarget[domid]).encode()
        return FakeXen.read(self, _t, path)
    def write(self, _t, path, value):
        if path.endswith("/memory/target"): self.xstarget[path.split("/")[3]] = int(value)
        FakeXen.write(self, _t, path, value)
def world(doms, used):
    w = World(16384); w.xen.__class__ = Xen2; w.xen.setmax = []; w.xen.xstarget = {}
    for d, mem, mx in doms:
        w.xen.add_domain(d, mem * MB, mx * MB); w.xen.xstarget[d] = mem * 1024
    w.domlist()
    for d, u in used: w.meminfo(d, u)
    return w
DOMS = (("0", 4096, 4096), ("1", 1000, 8000), ("2", 1000, 8000), ("3", 1000, 1200), ("4", 1000, 1200))
USED = (("0", 1500), ("1", 600), ("2", 600), ("3", 700), ("4", 300))

if PATCHED:
    # M1: a postponed balance is due, flag set, has_unknown_domains() fails for 120 s
    w = world(DOMS, USED); w.run_timers(w.now + 30)
    w.meminfo("1", 800); w.meminfo("1", 600)          # leaves a postponed balance (or applies one)
    w.meminfo("2", 700)
    pend = w.ss.deferred_balance_time is not None
    qmemmand.force_refresh_domain_list = True
    calls = []
    def boom():
        calls.append(w.now); raise OSError("hypercall failed")
    real = w.ss.has_unknown_domains; w.ss.has_unknown_domains = boom
    a0, r0 = w.applied, w.timer_runs
    w.run_timers(w.now + 120)
    gaps = sorted(set(round(b - a, 2) for a, b in zip(calls, calls[1:])))
    print("[%s] M1 postponed=%s; 120 s of failing has_unknown_domains(): calls %d, gaps %s s, timers pending %d, applied %d, lock free %s" % (
        name, pend, len(calls), gaps, len(w.timers), w.applied - a0, not qmemmand.GLOBAL_LOCK.locked()))
    w.ss.has_unknown_domains = real
    w.run_timers(w.now + 10)
    print("[%s] M1 ... 10 s after it works again: applied %d, timers pending %d, flag %s, deferred %s" % (
        name, w.applied - a0, len(w.timers), w.flag(), w.ss.deferred_balance_time))
    # M2: do_balance() itself fails in the timer
    w = world(DOMS, USED); w.run_timers(w.now + 30)
    w.meminfo("1", 800); w.meminfo("1", 600); w.meminfo("2", 700)
    pend = w.ss.deferred_balance_time is not None
    w.xen.getinfo_error = OSError("xc down"); r0 = w.timer_runs
    w.run_timers(w.now + 60)
    print("[%s] M2 postponed=%s; domain_getinfo fails 60 s: timer runs %d, timers pending %d, deferred %s, lock free %s" % (
        name, pend, w.timer_runs - r0, len(w.timers), w.ss.deferred_balance_time, not qmemmand.GLOBAL_LOCK.locked()))
    w.xen.getinfo_error = None; a0 = w.applied
    w.meminfo("2", 701); w.run_timers(w.now + 10)
    print("[%s] M2 ... xc works again, one meminfo event + 10 s: applied %d" % (name, w.applied - a0))

# M3: restart of qmemmand with running domains (3 and 4 sit at their maxmem)
w = world(DOMS, USED); w.run_timers(w.now + 30)
xen = w.xen; meminfo = dict(w.watcher.handle.meminfo); t_before = {d: w.ss.dom_dict[d].last_target // MB for d in w.ss.dom_dict}
w2 = World(16384); w2.now = w.now + 100
w2.xen = xen; w2.ss.xc = w2.ss.xs = xen; w2.watcher.handle = WatchHandle(xen); w2.watcher.handle.meminfo = meminfo
xen.setmax.clear(); xen.target_writes.clear()
w2.domlist()
t_read = {d: w2.ss.dom_dict[d].last_target // MB for d in w2.ss.dom_dict}
for d in sorted(meminfo): w2.watcher.meminfo_changed(d)    # watches fire once at registration
w2.run_timers(w2.now + 30)
first = sorted(set(d for d, _ in xen.setmax))
w2.meminfo("1", 1500); w2.run_timers(w2.now + 30)
print("[%s] M3 restart: targets before %s, read back from xenstore %s; setmaxmem after the initial meminfo events for %s; after a later real change for %s (applied %d)" % (
    name, t_before, t_read, first, sorted(set(d for d, _ in xen.setmax)), w2.applied))

# K3: 400-digit meminfo from qube 4, then a request that needs 1 GiB from the other qubes
w = world(DOMS, USED); w.run_timers(w.now + 30)
free0 = w.xen_free_mb()
w.meminfo_raw("4", b"9" * 400)
resp = w.request(str((free0 + 1024) * MB).encode())
print("[%s] K3 Xen free %d MiB; qube 4 writes a 400-digit meminfo; request_mem(free + 1 GiB) response: %r; lock free %s" % (name, free0, resp, not qmemmand.GLOBAL_LOCK.locked()))
