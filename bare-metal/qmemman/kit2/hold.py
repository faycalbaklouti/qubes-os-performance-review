# perf2bm scenario 3 (in a qube): allocate MiB in 64 MiB chunks at about 512 MiB/s, every page touched,
# and hold it until the unit is stopped. Usage: hold.py MIB
import sys
import time

mib = int(sys.argv[1])
chunks = []
t0 = time.monotonic()
for k in range(mib // 64):
    chunks.append(b"\x01" * (64 << 20))
    time.sleep(max(0.0, t0 + (k + 1) * 0.125 - time.monotonic()))
if mib % 64:
    chunks.append(b"\x01" * ((mib % 64) << 20))
print("held %d MiB after %.1f s" % (mib, time.monotonic() - t0), flush=True)
while True:
    time.sleep(3600)
