from adv_common import *
systemstate.MIN_SURPLUS_BALANCE_INTERVAL_S = float(sys.argv[1])
xen, ss = mkstate(8192, [("0", 1024, 1024, 4096), ("1", 1024, 400, 4000), ("2", 1024, 600, 4000), ("3", 1024, 800, 4000)])
t=time.monotonic(); ss.do_balance(); print("first balance took", time.monotonic()-t, "last_balance_time age", time.monotonic()-ss.last_balance_time); n0 = len(xen.target_writes)
ss.dom_dict["1"].mem_used = 500 * MB
print(pending_request(ss))
ss.do_balance(); print(len(xen.target_writes)-n0, ss.deferred_balance_time)
