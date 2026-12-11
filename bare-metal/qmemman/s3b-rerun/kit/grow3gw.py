# perf2bm scenario 3b (in the grower qube): grow3g.py (3 GiB in 64 MiB chunks at about 1 GiB/s, every page touched,
# hold 5 s, free) with a start signal: prints "ready", waits for a line on stdin, prints "started mono=..." and
# begins allocating at once, so dom0 can time the start over the qrexec pipe. Also prints MemTotal before the start,
# at the end of the ramp and at the end of the hold (to show the kernel really used memory above 1500 MiB).
# Rerun: the ready line carries the start state (MemTotal, MemAvailable, SwapTotal, SwapFree in kB).
import sys
import time


def vmstat():
    with open("/proc/vmstat") as f:
        vm = dict(line.split() for line in f)
    return {k: int(vm.get(k, -1)) for k in ("pswpin", "pswpout", "oom_kill")}


def meminfo(key):
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith(key + ":"):
                return int(line.split()[1])
    return -1


CHUNK = 64 << 20
N = 48
RATE = 1 << 30
v0, a0, m0 = vmstat(), meminfo("MemAvailable"), meminfo("MemTotal")
print("ready memtotal_kB=%d memavail_kB=%d swaptotal_kB=%d swapfree_kB=%d"
      % (m0, a0, meminfo("SwapTotal"), meminfo("SwapFree")), flush=True)
sys.stdin.readline()
t0 = time.monotonic()
print("started mono=%.6f" % t0, flush=True)
chunks = []
for k in range(N):
    chunks.append(b"\x01" * CHUNK)
    time.sleep(max(0.0, t0 + (k + 1) * CHUNK / RATE - time.monotonic()))
t1 = time.monotonic()
m1 = meminfo("MemTotal")
time.sleep(5)
v1, a1, m2 = vmstat(), meminfo("MemAvailable"), meminfo("MemTotal")
del chunks
print("alloc_3GiB_s=%.3f memavail_before_kB=%d memavail_after_kB=%d memtotal_before_kB=%d memtotal_ramp_end_kB=%d "
      "memtotal_hold_end_kB=%d pswpin=%d pswpout=%d oom_kill=%d"
      % (t1 - t0, a0, a1, m0, m1, m2, v1["pswpin"] - v0["pswpin"], v1["pswpout"] - v0["pswpout"],
         v1["oom_kill"] - v0["oom_kill"]), flush=True)
