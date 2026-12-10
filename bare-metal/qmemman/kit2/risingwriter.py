# perf2bm scenario 8 (in a qube, as root): write a rising used-memory value (kB) to this
# qube's memory/meminfo 10 times a second; each value is 301 MiB above the previous one.
import subprocess
import sys
import time

dur = float(sys.argv[1])
v = int(subprocess.check_output(["xenstore-read", "memory/meminfo"]))
first = v
t0 = time.monotonic()
k = 0
while time.monotonic() - t0 < dur:
    k += 1
    v += 301 * 1024
    subprocess.run(["xenstore-write", "memory/meminfo", str(v)], check=True)
    time.sleep(max(0.0, t0 + k * 0.1 - time.monotonic()))
print("writes=%d first_kB=%d last_kB=%d secs=%.2f" % (k, first, v, time.monotonic() - t0))
