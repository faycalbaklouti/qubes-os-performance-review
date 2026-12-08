# qmemman-fix: real threads + real clock check of the qmemmand deferred-balance glue (no Xen, fake
# SystemState). Verifies that the Timer fires on its own, runs do_balance() in another thread while
# holding GLOBAL_LOCK, waits for the domain-list refresh, and never runs two timers at once.
import importlib
import sys
import threading
import time
import types

for m in ("xen", "xen.lowlevel", "xen.lowlevel.xc", "xen.lowlevel.xs"):
    sys.modules[m] = types.ModuleType(m)
sys.modules["xen"].lowlevel = sys.modules["xen.lowlevel"]
sys.modules["xen.lowlevel"].xs = sys.modules["xen.lowlevel.xs"]
sys.modules["xen.lowlevel"].xc = sys.modules["xen.lowlevel.xc"]
qmd = importlib.import_module("qubes.tools.qmemmand")
sst = importlib.import_module("qubes.qmemman.systemstate")
sst.MIN_SURPLUS_BALANCE_INTERVAL_S = 0.5


class FakeState:
    def __init__(self):
        self.deferred_balance_time = None
        self.calls = []

    def do_balance(self):
        # GLOBAL_LOCK must be held by the caller (non-blocking acquire fails)
        held = not qmd.GLOBAL_LOCK.acquire(blocking=False)
        if not held:
            qmd.GLOBAL_LOCK.release()
        self.calls.append((time.monotonic(), threading.current_thread().name, held))


st = FakeState()
qmd.system_state = st
main = threading.current_thread().name
ok = True

# 1. a deferred balance due in 0.3 s fires once, from a timer thread, with the lock held
t0 = time.monotonic()
st.deferred_balance_time = t0 + 0.3
with qmd.GLOBAL_LOCK:
    qmd.schedule_deferred_balance()
    qmd.schedule_deferred_balance()          # second call must not start a second timer
time.sleep(0.8)
print("1: calls", [(round(t - t0, 2), n != main, h) for t, n, h in st.calls], "pending timer", qmd.deferred_balance_timer)
ok &= len(st.calls) == 1 and st.calls[0][1] != main and st.calls[0][2] and 0.25 < st.calls[0][0] - t0 < 0.6
ok &= st.deferred_balance_time is None and qmd.deferred_balance_timer is None

# 2. domain list refresh pending: no balance, retried MIN_SURPLUS_BALANCE_INTERVAL_S later, then runs
st.calls.clear()
qmd.force_refresh_domain_list = True
t0 = time.monotonic()
st.deferred_balance_time = t0 + 0.1
with qmd.GLOBAL_LOCK:
    qmd.schedule_deferred_balance()
time.sleep(0.3)
c_during = len(st.calls)
qmd.force_refresh_domain_list = False        # as XSWatcher.meminfo_changed() does after the refresh
time.sleep(0.8)
print("2: calls while refresh pending", c_during, "after", [(round(t - t0, 2), h) for t, n, h in st.calls])
ok &= c_during == 0 and len(st.calls) == 1 and 0.5 < st.calls[0][0] - t0 < 0.9 and st.calls[0][2]

# 3. the timer waits for GLOBAL_LOCK held by someone else (e.g. a VM start in the request handler)
st.calls.clear()
t0 = time.monotonic()
st.deferred_balance_time = t0 + 0.1
with qmd.GLOBAL_LOCK:
    qmd.schedule_deferred_balance()
    time.sleep(0.5)                          # lock held across the due time
    c_held = len(st.calls)
time.sleep(0.2)
print("3: calls while lock held", c_held, "after release", [(round(t - t0, 2), h) for t, n, h in st.calls])
ok &= c_held == 0 and len(st.calls) == 1 and st.calls[0][0] - t0 >= 0.5
print("REAL-THREAD CHECK", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
