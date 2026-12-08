# qmemman-fix live workload (inside the throwaway qube pb-qmm-1): allocate and touch 40-120 MiB,
# hold it 0.5-2 s, free it, wait 0.5-2 s; repeat for DUR seconds.  Same seed in every run.
import random
import sys
import time

random.seed(1)
end = time.time() + float(sys.argv[1])
cycles = 0
while time.time() < end:
    b = b"\x01" * (random.randint(40, 120) << 20)
    time.sleep(random.uniform(0.5, 2.0))
    del b
    time.sleep(random.uniform(0.5, 2.0))
    cycles += 1
print("workload cycles", cycles)
