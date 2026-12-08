# A: threading.Timer.start() fails once (RuntimeError: cannot start new thread).
from adv_common import *
systemstate.MIN_SURPLUS_BALANCE_INTERVAL_S = 0.3
xen, ss = mkstate(8192, [("0", 1024, 1024, 4096), ("1", 1024, 400, 4000), ("2", 1024, 600, 4000), ("3", 1024, 800, 4000)])
ss.do_balance(); n0 = len(xen.target_writes)
real_timer = threading.Timer
class FailingTimer(real_timer):
    fail = True
    def start(self):
        if FailingTimer.fail:
            FailingTimer.fail = False
            raise RuntimeError("can not start new thread")
        super().start()
qmemmand.threading.Timer = FailingTimer
ss.dom_dict["1"].mem_used = 500 * MB
time.sleep(0.05)
ss.do_balance()                      # postponed (inside the window)
print("postponed, deferred_balance_time set:", ss.deferred_balance_time is not None, "writes", len(xen.target_writes) - n0)
try:
    with qmemmand.GLOBAL_LOCK:
        qmemmand.schedule_deferred_balance()
except RuntimeError as e:
    print("schedule_deferred_balance raised:", e)
print("deferred_balance_timer after failed start:", qmemmand.deferred_balance_timer)
time.sleep(1.0)
with qmemmand.GLOBAL_LOCK:
    qmemmand.schedule_deferred_balance()   # Timer class works again now
time.sleep(1.0)
print("1 s later, after another schedule call: writes", len(xen.target_writes) - n0, "timer obj still", qmemmand.deferred_balance_timer is not None,
      "pending (urgent, significant, MiB):", pending_request(ss))
# degraded mode: the next meminfo event after the window applies it
ss.do_balance()
print("next do_balance() from an event: writes", len(xen.target_writes) - n0, "pending:", pending_request(ss))
