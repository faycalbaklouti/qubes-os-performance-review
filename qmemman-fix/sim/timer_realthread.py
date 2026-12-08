# qmemman-fix: real threads + real clock check of the qmemmand deferred-balance glue (no Xen, fake
# SystemState). Verifies that the Timer fires on its own and runs do_balance() in another thread
# while holding GLOBAL_LOCK; that it waits while a new domain is unknown, balances once it is known,
# and clears a stale force_refresh_domain_list; that it waits for GLOBAL_LOCK held by another
# thread; and that a failed Timer.start() does not disable deferred balancing.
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
        self.unknown = False
        self.calls = []

    def has_unknown_domains(self):
        return self.unknown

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


def schedule(due):
    st.deferred_balance_time = due
    with qmd.GLOBAL_LOCK:
        qmd.schedule_deferred_balance()


# 1. a deferred balance due in 0.3 s fires once, from a timer thread, with the lock held
t0 = time.monotonic()
schedule(t0 + 0.3)
with qmd.GLOBAL_LOCK:
    qmd.schedule_deferred_balance()          # second call must not start a second timer
time.sleep(0.8)
print("1: calls", [(round(t - t0, 2), n != main, h) for t, n, h in st.calls], "pending timer",
      qmd.deferred_balance_timer)
ok &= len(st.calls) == 1 and st.calls[0][1] != main and st.calls[0][2] and 0.25 < st.calls[0][0] - t0 < 0.6
ok &= st.deferred_balance_time is None and qmd.deferred_balance_timer is None

# 2. VM start: a domain unknown to XSWatcher exists -> no balance; retried 0.5 s later; once
#    XSWatcher added it (and cleared the flag) the retry balances
st.calls.clear()
qmd.force_refresh_domain_list = True
st.unknown = True
t0 = time.monotonic()
schedule(t0 + 0.1)
time.sleep(0.3)
c_during = len(st.calls)
st.unknown = False
with qmd.GLOBAL_LOCK:
    qmd.force_refresh_domain_list = False    # XSWatcher.domain_list_changed()
time.sleep(0.6)
print("2: calls while the new domain is unknown", c_during, "after it is added",
      [(round(t - t0, 2), h) for t, n, h in st.calls])
ok &= c_during == 0 and len(st.calls) == 1 and 0.5 < st.calls[0][0] - t0 < 0.8 and st.calls[0][2]

# 2b. stale flag (memory granted, no domain created): balance at the due time, flag cleared
st.calls.clear()
qmd.force_refresh_domain_list = True
t0 = time.monotonic()
schedule(t0 + 0.1)
time.sleep(0.4)
print("2b: stale flag: calls", [(round(t - t0, 2), h) for t, n, h in st.calls], "flag after",
      qmd.force_refresh_domain_list)
ok &= len(st.calls) == 1 and st.calls[0][0] - t0 < 0.3 and not qmd.force_refresh_domain_list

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

# 4. Timer.start() fails once (cannot start new thread): next schedule works and the balance runs
st.calls.clear()
real_start = threading.Timer.start
fail = [True]


def failing_start(self):
    if fail[0]:
        fail[0] = False
        raise RuntimeError("can't start new thread")
    real_start(self)


threading.Timer.start = failing_start
t0 = time.monotonic()
try:
    schedule(t0 + 0.1)
    raised = False
except RuntimeError:
    raised = True
timer_after_failure = qmd.deferred_balance_timer
schedule(t0 + 0.1)                           # e.g. from the next meminfo update
time.sleep(0.4)
threading.Timer.start = real_start
print("4: start failed:", raised, "timer after failure:", timer_after_failure, "calls after retry",
      [(round(t - t0, 2), h) for t, n, h in st.calls])
ok &= raised and timer_after_failure is None and len(st.calls) == 1
# 5. has_unknown_domains() raises in the timer thread (failed hypercall): the error is logged, the
#    lock released, and the balance retried 0.5 s later; the retry balances
st.calls.clear()
qmd.force_refresh_domain_list = True
errors = [OSError("hypercall failed")]


def unknown_or_error():
    if errors:
        raise errors.pop()
    return False


st.has_unknown_domains = unknown_or_error
t0 = time.monotonic()
schedule(t0 + 0.1)
time.sleep(0.3)
lock_free = qmd.GLOBAL_LOCK.acquire(timeout=1)
if lock_free:
    qmd.GLOBAL_LOCK.release()
c_during = len(st.calls)
time.sleep(0.8)
print("5: has_unknown_domains() failed once: lock free", lock_free, "calls before the retry", c_during,
      "after", [(round(t - t0, 2), h) for t, n, h in st.calls])
ok &= lock_free and c_during == 0 and len(st.calls) == 1 and 0.5 < st.calls[0][0] - t0 < 1.0
print("REAL-THREAD CHECK", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
