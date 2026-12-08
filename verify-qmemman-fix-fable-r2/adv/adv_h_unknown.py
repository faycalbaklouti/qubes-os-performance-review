# H: force_refresh_domain_list rework - what is left of the endless timer / stranded memory paths.
import sys
from r2common import *
name = os.path.basename(TREE)
def world():
    w = World(16384)
    for d, mx in (("0", 4096), ("1", 16000), ("2", 16000)): w.xen.add_domain(d, 1024 * MB, mx * MB)
    w.domlist()
    for d, u in (("0", 1024), ("1", 600), ("2", 600)): w.meminfo(d, u)
    w.run_timers(w.now + 60); w.xen.target_writes.clear(); w.timer_runs = 0; w.applied = 0
    return w
def postponed(w):          # leave a surplus balance postponed (patched trees only)
    w.meminfo("1", 900); w.now += 1; w.meminfo("1", 600)
    return getattr(w.ss, "deferred_balance_time", None)
def report(tag, w): print("[%s] %-58s free %5d MiB | applied %d | timer runs %2d | timers pending %d | flag %s" % (
    name, tag, w.xen_free_mb(), w.applied, w.timer_runs, len(w.timers), w.flag()))

# H1: VM start fails after do_balloon() (storage.start(), domain-pre-spawn or libvirt fails: qubesvm.py:1576-1643), quiet system,
#     NO balance postponed at that moment.
w = world(); w.now += 30
w.request(str(2000 * MB).encode()); w.applied = 0
w.run_timers(w.now + 120); report("H1 failed start, nothing postponed, 120 s quiet", w)
w.meminfo("1", 610); w.run_timers(w.now + 10); report("H1 ... then one meminfo event + 10 s", w)

# H2: same with a balance postponed before the request
w = world(); due = postponed(w); w.request(str(2000 * MB).encode()); w.applied = 0
w.run_timers(w.now + 120); report("H2 failed start, balance postponed before, 120 s quiet", w)

# H3: qube without meminfo-writer (PCI qube / maxmem=0 / HVM without agent) + its stubdomain start, quiet system
w = world(); due = postponed(w); w.request(str(600 * MB).encode())
w.xen.add_domain("5", 400 * MB, 400 * MB); w.xen.add_domain("6", 144 * MB, 144 * MB)   # qube + stubdom, both in xenstore
w.applied = 0; w.run_timers(w.now + 4.5); report("H3 no-meminfo qube+stubdom started, before @introduceDomain", w)
w.domlist(); w.run_timers(w.now + 120); report("H3 ... after @introduceDomain, 120 s quiet", w)

# H4: flag set and Xen keeps a non-dying domain that has no /local/domain/<id>/domid (never becomes known), quiet system
w = world(); due = postponed(w); w.request(str(600 * MB).encode())
w.xen.add_domain("7", 400 * MB, 400 * MB, xs=False)
w.applied = 0; w.run_timers(w.now + 300); report("H4 persistent unknown Xen domain, 300 s quiet", w)
w.meminfo("1", 610); w.run_timers(w.now + 10); report("H4 ... then one meminfo event + 10 s", w)

# H5: domain being destroyed: libxl removed /local/domain/<id> before xc_domain_destroy() finished (not flagged dying until dead)
w = world(); due = postponed(w); w.request(str(600 * MB).encode())
w.xen.add_domain("5", 400 * MB, 400 * MB); w.xen.xs_known.discard("2")     # new qube 5 known to xenstore; qube 2 mid-destroy
w.domlist()   # @introduceDomain: adds 5, drops 2, clears the flag
w.request(str(600 * MB).encode())   # another start that fails -> flag set again, while 2 is still being destroyed
w.applied = 0; w.run_timers(w.now + 7); report("H5 failed start while another qube is mid-destroy, +7 s", w)
w.xen.del_domain("2"); w.domlist(); w.run_timers(w.now + 30); report("H5 ... destroy finished (@releaseDomain) + 30 s", w)

# H6: xc.domain_getinfo() raises inside has_unknown_domains() in the timer thread
if PATCHED:
    w = world(); due = postponed(w); w.request(str(600 * MB).encode())
    w.xen.getinfo_error = OSError("hypercall failed")
    try:
        w.run_timers(w.now + 10); print("[%s] H6 timer survived" % name)
    except Exception as e:
        print("[%s] H6 deferred_balance() raised %r out of the timer thread; lock held: %s, timer global: %r, deferred_balance_time set: %s" % (
            name, e, qmemmand.GLOBAL_LOCK.locked(), qmemmand.deferred_balance_timer, w.ss.deferred_balance_time is not None))
    w.xen.getinfo_error = None; w.applied = 0
    w.run_timers(w.now + 60); report("H6 ... 60 s quiet after the error went away", w)
    w.meminfo("1", 610); w.run_timers(w.now + 10); report("H6 ... then one meminfo event + 10 s", w)
