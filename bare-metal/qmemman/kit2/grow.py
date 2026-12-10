# perf2bm scenario 3 (in a qube): allocate MIB in 64 MiB chunks at RATE MiB/s (every page touched), hold 5 s,
# free. Prints timing and vmstat deltas. Usage: grow.py MIB RATE
import sys
import time


def vmstat():
    with open("/proc/vmstat") as f:
        vm = dict(line.split() for line in f)
    return {k: int(vm.get(k, -1)) for k in ("pswpin", "pswpout", "oom_kill")}


CHUNK = 64 << 20
N = int(sys.argv[1]) // 64
RATE = int(sys.argv[2]) << 20
v0 = vmstat()
t0 = time.monotonic()
chunks = []
for k in range(N):
    chunks.append(b"\x01" * CHUNK)
    time.sleep(max(0.0, t0 + (k + 1) * CHUNK / RATE - time.monotonic()))
t1 = time.monotonic()
time.sleep(5)
v1 = vmstat()
del chunks
print("alloc_s=%.3f pswpin=%d pswpout=%d oom_kill=%d"
      % (t1 - t0, v1["pswpin"] - v0["pswpin"], v1["pswpout"] - v0["pswpout"], v1["oom_kill"] - v0["oom_kill"]))
