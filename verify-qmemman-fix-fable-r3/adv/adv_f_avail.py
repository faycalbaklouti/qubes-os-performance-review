# F: value of qmemman-avail-mem right after an APPLIED balance (timer or leading edge), no further events.
from adv_common import *
def truth(ss):
    ss.refresh_mem_actual()
    return algo.mem_info(ss.get_free_xen_mem() - systemstate.XEN_FREE_MEM_LEFT, ss.dom_dict)["total_available_mem"]
def filev():
    return int(open(qubes.config.qmemman_avail_mem_file).read())
xen, ss = mkstate(16384, [("0", 2048, 1500, 4096)] + [(str(i), 1024, 400 + 50 * i, 8000) for i in range(1, 7)])
ss.do_balance()
print("after initial balance: file %d MiB, recomputed from refreshed state %d MiB" % (filev() // MB, truth(ss) // MB))
ss.last_balance_time -= 60
# qube 6 shuts down: its memory returns to Xen; balance applied (window over)
del xen.mem["6"]; ss.del_domain("6")
ss.do_balance()
f = filev(); t = truth(ss)
print("after the applied balance that re-spreads a stopped qube: file %d MiB, true %d MiB, error %+d MiB" % (f // MB, t // MB, (f - t) // MB))
ss.do_balance()
print("after the next (skipped) decision: file %d MiB, true %d MiB" % (filev() // MB, truth(ss) // MB))
