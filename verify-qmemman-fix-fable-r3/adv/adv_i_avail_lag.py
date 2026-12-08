# I: qmemman-avail-mem right after an applied balance when balloons LAG (round 1 used instant balloons only).
# Truth = total_available_mem recomputed from a refreshed state; it must not depend on how far the balloons got
# (T - P is conserved by a balance).
from r2common import *
name = os.path.basename(TREE)
def avail_file(): return int(open(qubes.config.qmemman_avail_mem_file).read()) // MB
def truth(w):
    w.ss.refresh_mem_actual()
    return algo.mem_info(w.ss.get_free_xen_mem() - systemstate.XEN_FREE_MEM_LEFT, w.ss.dom_dict)["total_available_mem"] // MB
for lag in (False, True):
    w = World(16384, lag=lag)
    for d, mx in (("0", 4096), ("1", 16000), ("2", 16000), ("3", 16000)): w.xen.add_domain(d, 1024 * MB, mx * MB)
    w.domlist()
    for d, u in (("0", 1024), ("1", 600), ("2", 600), ("3", 600)): w.meminfo(d, u)
    w.xen.settle(); w.run_timers(w.now + 60); w.xen.settle()
    w.meminfo("1", 640); w.xen.settle(); w.run_timers(w.now + 60); w.xen.settle()
    # qube 3 shuts down: its memory is handed to the others (acceptors only, memory comes from Xen free)
    w.xen.del_domain("3"); w.applied = 0; w.domlist()
    f0, t0 = avail_file(), truth(w)
    w.xen.settle(0.5); t1 = truth(w); w.xen.settle(); t2 = truth(w)
    print("[%s] lag=%-5s shutdown re-spread: applied %d | file %5d MiB | truth right after %5d, half ballooned %5d, settled %5d MiB | file error %+d MiB" % (
        name, lag, w.applied, f0, t0, t1, t2, f0 - t2))
    # donor -> acceptor transfer: qube 1 grows by 2 GiB (urgent path), donors lag
    w.run_timers(w.now + 60); w.applied = 0
    w.meminfo("1", 2700)
    f0, t0 = avail_file(), truth(w); w.xen.settle(); t2 = truth(w)
    print("[%s] lag=%-5s growth transfer  : applied %d | file %5d MiB | truth right after %5d, settled %5d MiB | file error %+d MiB" % (name, lag, w.applied, f0, t0, t2, f0 - t2))
