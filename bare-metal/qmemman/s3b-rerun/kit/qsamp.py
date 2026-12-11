# perf2bm guest sampler (runs in each throwaway qube, read-only).
# Once a second: wall mono MemTotal MemFree MemAvailable SwapTotal SwapFree (kB)
# pswpin pswpout oom_kill (vmstat) xen-balloon kthread utime+stime ticks.
import os
import time

OUT = "/home/user/perf2bm/qsamp.log"


def balloon_pid():
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                with open("/proc/%s/comm" % p) as f:
                    if f.read().strip() == "xen-balloon":
                        return p
            except OSError:
                pass
    return None


def ticks(pid):
    try:
        with open("/proc/%s/stat" % pid) as f:
            rest = f.read().rsplit(")", 1)[1].split()
        return int(rest[11]) + int(rest[12])
    except (OSError, IndexError, TypeError):
        return -1


pid = balloon_pid()
out = open(OUT, "a", buffering=1)
out.write("# start wall=%.3f balloon_pid=%s\n" % (time.time(), pid))
t0 = time.monotonic()
k = 0
while True:
    with open("/proc/meminfo") as f:
        mi = {l.split(":")[0]: l.split()[1] for l in f}
    with open("/proc/vmstat") as f:
        vm = dict(l.split() for l in f)
    t = ticks(pid)
    if t < 0:
        pid = balloon_pid()
        t = ticks(pid)
    out.write("%.3f %.3f %s %s %s %s %s %s %s %s %d\n" % (
        time.time(), time.monotonic(), mi["MemTotal"], mi["MemFree"], mi["MemAvailable"],
        mi["SwapTotal"], mi["SwapFree"], vm["pswpin"], vm["pswpout"], vm.get("oom_kill", "-1"), t))
    k += 1
    time.sleep(max(0.0, t0 + k - time.monotonic()))
