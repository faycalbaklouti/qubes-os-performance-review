# B: VM start finished (force_refresh_domain_list=True) while a balance is postponed, and no qube writes meminfo afterwards.
from adv_common import *
systemstate.MIN_SURPLUS_BALANCE_INTERVAL_S = 0.5
xen, ss = mkstate(8192, [("0", 1024, 1024, 4096), ("1", 1024, 400, 4000), ("2", 1024, 600, 4000), ("3", 1024, 800, 4000)])
ss.do_balance(); n0 = len(xen.target_writes)
fired = []
real_timer = threading.Timer
class CountingTimer(real_timer):
    def run(self):
        fired.append(time.monotonic()); super().run()
qmemmand.threading.Timer = CountingTimer
ss.dom_dict["1"].mem_used = 500 * MB
ss.do_balance()                              # postponed
with qmemmand.GLOBAL_LOCK:
    qmemmand.schedule_deferred_balance()
    qmemmand.force_refresh_domain_list = True   # as QMemmanReqHandler does when the client disconnects
# the watcher handles @introduceDomain (does not clear the flag, upstream behaviour) -- no meminfo event follows
t0 = time.monotonic()
time.sleep(5.0)
print("5.0 s (= 10 intervals) without meminfo events: timer threads run:", len(fired), "target writes:", len(xen.target_writes) - n0,
      "pending:", pending_request(ss), "threads alive:", threading.active_count())
# a meminfo event clears the flag (watcher) and balances
w = qmemmand.XSWatcher.__new__(qmemmand.XSWatcher)
import unittest.mock
w.log = unittest.mock.Mock(); w.handle = unittest.mock.Mock()
w.handle.read.side_effect = lambda t, p: b"1" if p.endswith("/domid") else str(500 * 1024).encode()
w.handle.ls.return_value = ["0", "1", "2", "3"]
w.watch_token_dict = {d: None for d in "0123"}
w.meminfo_changed("1")
time.sleep(1.2)
print("after one meminfo event: writes", len(xen.target_writes) - n0, "pending:", pending_request(ss), "timer:", qmemmand.deferred_balance_timer,
      "deferred:", ss.deferred_balance_time, "timers run total:", len(fired))
