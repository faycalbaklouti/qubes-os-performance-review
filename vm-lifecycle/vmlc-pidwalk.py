#!/usr/bin/python3
"""Non-invasive process spawn/exit logger (read-only /proc polling).

usage: pidwalk.py OUTFILE MAX_SECONDS [INTERVAL_MS]
Stops early when the file OUTFILE.stop exists.
Each line: first_seen_wall gone_wall dur_s pid ppid comm | cmdline
(first_seen/gone have ~INTERVAL resolution; processes shorter than the
interval may be missed, which is stated in the report).
"""
import os
import sys
import time

out, maxsec = sys.argv[1], float(sys.argv[2])
interval = float(sys.argv[3]) / 1000 if len(sys.argv) > 3 else 0.004
me = os.getpid()
stopfile = out + ".stop"


def pids():
    return {int(p) for p in os.listdir("/proc") if p.isdigit()}


def info(pid):
    try:
        with open("/proc/%d/stat" % pid, "rb") as f:
            st = f.read().decode("ascii", "replace")
        comm = st[st.index("(") + 1:st.rindex(")")]
        ppid = int(st[st.rindex(")") + 2:].split()[1])
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            cmd = f.read().replace(b"\0", b" ").decode("utf-8", "replace")
        return ppid, comm, cmd.strip()[:300]
    except (OSError, ValueError):
        return None


known = pids()
alive = {}
done = []
t_end = time.time() + maxsec
while time.time() < t_end and not os.path.exists(stopfile):
    now = time.time()
    cur = pids()
    for pid in cur - known:
        i = info(pid)
        if i is None or i[0] == me:
            continue
        alive[pid] = (now, i)
    for pid in list(alive):
        if pid not in cur:
            first, i = alive.pop(pid)
            done.append((first, now, pid, i))
        else:
            # exec may change cmdline after fork; refresh once if empty/shell
            first, i = alive[pid]
            if now - first < 0.05:
                j = info(pid)
                if j and j[2] != i[2]:
                    alive[pid] = (first, j)
    known = cur
    time.sleep(interval)
now = time.time()
for pid, (first, i) in alive.items():
    done.append((first, None, pid, i))
done.sort(key=lambda x: x[0])
with open(out, "w") as f:
    for first, gone, pid, (ppid, comm, cmd) in done:
        g = "%.3f" % gone if gone else "alive"
        d = "%.3f" % (gone - first) if gone else "-"
        f.write("%.3f %s %s %d %d %s | %s\n" % (first, g, d, pid, ppid, comm, cmd))
