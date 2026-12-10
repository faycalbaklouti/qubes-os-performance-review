# perf2b2 growth probe: grow used memory by 1 GiB at once, hold 15 s.
import subprocess
import time


def meminfo():
    out = {}
    with open("/proc/meminfo") as f:
        for line in f:
            key, val = line.split(":")
            out[key] = int(val.split()[0])
    return out


m0 = meminfo()
t0 = time.monotonic()
chunks = [b"\x01" * (64 << 20) for _ in range(16)]
t1 = time.monotonic()
time.sleep(15)
m1 = meminfo()
print("alloc_1GiB_s=%.3f" % (t1 - t0))
for key in ("MemTotal", "MemFree", "MemAvailable", "SwapTotal", "SwapFree"):
    print("%s_kB before=%d after15s=%d" % (key, m0[key], m1[key]))
dmesg = subprocess.run(["dmesg"], capture_output=True, text=True).stdout
print("dmesg_out_of_memory_lines=%d" % dmesg.lower().count("out of memory"))
del chunks
