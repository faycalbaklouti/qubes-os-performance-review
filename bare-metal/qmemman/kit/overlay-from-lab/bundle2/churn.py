# perf2b2 churn load: used memory +85 MiB / -85 MiB, one change per second.
import time

N = 85 * 1024 * 1024
t0 = time.monotonic()
k = 0
while True:
    b = b"\x01" * N  # touches every page
    k += 1
    time.sleep(max(0.0, t0 + k - time.monotonic()))
    del b  # freed (munmap)
    k += 1
    time.sleep(max(0.0, t0 + k - time.monotonic()))
