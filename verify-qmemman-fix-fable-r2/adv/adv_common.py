# verify-qmemman-fix-fable: adversarial harness around the REAL patched modules (tree in sys.argv[1]).
import logging, os, sys, tempfile, threading, time, random
TREE = os.environ.get("QTREE")
sys.path.insert(0, TREE)
logging.disable(logging.CRITICAL)
import qubes.config
import qubes.qmemman.algo as algo
import qubes.tests.qmemman as T
systemstate, qmemmand, FakeXen = T.systemstate, T.qmemmand, T.FakeXen
MB = 1024 * 1024
tmp = tempfile.mkdtemp(prefix="qmmadv-", dir="/dev/shm")
qubes.config.qmemman_avail_mem_file = os.path.join(tmp, "avail")

def mkstate(total_mb, doms):
    """doms: list of (domid, mem_mb, used_mb, max_mb)"""
    xen = FakeXen(total_mb * MB)
    ss = systemstate.SystemState()
    ss.xc = ss.xs = xen
    ss.all_phys_mem = total_mb * MB
    for domid, mem, used, mx in doms:
        xen.add_domain(domid, mem * MB, mx * MB)
        ss.add_domain(domid)
        ss.dom_dict[domid].last_target = mem * MB
        if used is not None:
            ss.dom_dict[domid].mem_used = used * MB
    qmemmand.system_state = ss
    qmemmand.deferred_balance_timer = None
    qmemmand.force_refresh_domain_list = False
    return xen, ss

def pending_request(ss):
    """(urgent, significant, sum of positive target changes MiB) for the current state"""
    ss.refresh_mem_actual()
    xenfree = ss.get_free_xen_mem()
    reqs = algo.balance(xenfree - systemstate.XEN_FREE_MEM_LEFT, ss.dom_dict)
    urgent = ss.is_balance_req_urgent(reqs, xenfree)
    sig = ss.is_balance_req_significant(reqs, xenfree)
    return urgent, sig, sum(abs(m - ss.dom_dict[d].last_target) for d, m in reqs) // MB
