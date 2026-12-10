#!/usr/bin/python3
"""perf2bm scenario 3 (dom0): set the memory held in each of the 9 holder qubes so that qmemman's spare memory
(total_available_mem as availcmp.py recomputes it, grower idle) ends near TARGET MiB. Holding 1 MiB more in each
holder raises the sum of preferred memory by about 9 x 1.3 MiB. Usage: calib.py TARGET_MIB [CURRENT_HOLD_MIB]
"""
import statistics
import subprocess
import sys
import time

Q = "/root/perf2bm-qm"
HOLDERS = ["perf2bm-qm-h%d" % i for i in range(1, 10)]


def spare():
    out = subprocess.run(["python3", Q + "/bin/availcmp.py", "6", "0.5"], capture_output=True, text=True,
                         check=True).stdout
    return statistics.median(int(line.split()[2]) for line in out.splitlines() if len(line.split()) == 5)


def hold(mib):
    for q in HOLDERS:
        cmd = ("systemctl stop perf2bm-hold 2>/dev/null; systemctl reset-failed perf2bm-hold 2>/dev/null; "
               "systemd-run -q --unit=perf2bm-hold python3 /home/user/perf2bm/hold.py %d" % mib)
        subprocess.run(["timeout", "60", "qvm-run", "-p", "-u", "root", q, cmd], stdin=subprocess.DEVNULL, check=True)
        time.sleep(mib / 512 + 1)
    time.sleep(20)


def main():
    target = int(sys.argv[1])
    cur = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    s = spare()
    print("start: %d MiB held per holder, spare %d MiB" % (cur, s), flush=True)
    for step in range(1, 4):
        if abs(s - target) <= 200:
            break
        cur = max(0, int(cur + (s - target) / 11.7))
        hold(cur)
        s = spare()
        print("step %d: %d MiB held per holder, spare %d MiB" % (step, cur, s), flush=True)
    print("CALIB target=%d hold=%d spare=%d" % (target, cur, s))


main()
