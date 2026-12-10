# perf2bm scenario 2 (in a qube): allocate 3 GiB in 64 MiB chunks at about 1 GiB/s
# (every page touched), hold 5 s, free. Prints timing and vmstat deltas.
import time


def vmstat():
    with open("/proc/vmstat") as f:
        vm = dict(line.split() for line in f)
    return {k: int(vm.get(k, -1)) for k in ("pswpin", "pswpout", "oom_kill")}


def memavail():
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1])
    return -1


CHUNK = 64 << 20
N = 48
RATE = 1 << 30
v0, a0 = vmstat(), memavail()
t0 = time.monotonic()
chunks = []
for k in range(N):
    chunks.append(b"\x01" * CHUNK)
    time.sleep(max(0.0, t0 + (k + 1) * CHUNK / RATE - time.monotonic()))
t1 = time.monotonic()
time.sleep(5)
v1, a1 = vmstat(), memavail()
del chunks
print("alloc_3GiB_s=%.3f memavail_before_kB=%d memavail_after_kB=%d pswpin=%d pswpout=%d oom_kill=%d"
      % (t1 - t0, a0, a1, v1["pswpin"] - v0["pswpin"], v1["pswpout"] - v0["pswpout"], v1["oom_kill"] - v0["oom_kill"]))
