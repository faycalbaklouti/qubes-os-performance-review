#!/usr/bin/python3
# Real-hardware observation (read-only + one modest allocation in THIS qube):
# how fast do meminfo-writer (unmodified 4.3.19) and qmemman react to a burst?
import os, subprocess, sys, threading, time
MB = int(sys.argv[1]); RATE = int(sys.argv[2]); OUT = sys.argv[3]
PRE, HOLD, POST = 4.0, 4.0, 4.0
fm = os.open("/proc/meminfo", os.O_RDONLY)
fc = os.open("/sys/devices/system/xen_memory/xen_memory0/info/current_kb", os.O_RDONLY)
ft = os.open("/sys/devices/system/xen_memory/xen_memory0/target_kb", os.O_RDONLY)
t0 = time.monotonic(); ev = []; rows = []; stop = False
def watch(key):
    p = subprocess.Popen(["xenstore-watch", "memory/" + key], stdout=subprocess.PIPE)
    procs.append(p)
    for _ in p.stdout:
        t = time.monotonic() - t0
        try: v = subprocess.run(["xenstore-read", "memory/" + key], capture_output=True, text=True).stdout.strip()
        except Exception: v = "?"
        ev.append((t, key, v))
procs = []
for k in ("meminfo", "target"):
    threading.Thread(target=watch, args=(k,), daemon=True).start()
def sample():
    while not stop:
        mi = os.pread(fm, 2048, 0).decode(); d = {}
        for line in mi.splitlines()[:18]:
            k, v = line.split(":"); d[k] = int(v.split()[0])
        cur = int(os.pread(fc, 32, 0)); tgt = int(os.pread(ft, 32, 0))
        used = cur - d["Buffers"] - d["Cached"] - d["MemFree"] + d["SwapTotal"] - d["SwapFree"]
        rows.append((time.monotonic() - t0, used, cur, tgt, d["MemFree"], d["Cached"] + d["Buffers"], d["SwapTotal"] - d["SwapFree"], d["MemAvailable"]))
        time.sleep(0.01)
threading.Thread(target=sample, daemon=True).start()
time.sleep(PRE)
tb = time.monotonic() - t0; held = []; chunk = 4
for i in range(MB // chunk):
    held.append(bytearray(chunk << 20))
    want = tb + (i + 1) * chunk / RATE
    d = want - (time.monotonic() - t0)
    if d > 0: time.sleep(d)
te = time.monotonic() - t0
time.sleep(HOLD); tf = time.monotonic() - t0; held = None; time.sleep(POST); stop = True
for p in procs: p.kill()
with open(OUT, "w") as f:
    f.write("# burst %d MB at %d MB/s: start %.3f end %.3f free %.3f\n" % (MB, RATE, tb, te, tf))
    for e in ev: f.write("EV %.3f %s %s\n" % e)
    for r in rows[::5]: f.write("S %.3f used=%d cur=%d tgt=%d free=%d cache=%d swap=%d avail=%d\n" % r)
pre = [r for r in rows if r[0] < tb][-1]
print("burst %d MB @ %d MB/s, actual duration %.3f s" % (MB, RATE, te - tb))
print("before: used=%d cur=%d tgt=%d free=%d cache=%d swap=%d avail=%d (kB) used/cur=%.3f" % (pre[1:] + (pre[1] / pre[2],)))
def up_t(tg, t):
    return min(e[0] for e in tg if e[0] >= t)
mi = [e for e in ev if e[1] == "meminfo" and e[0] > tb]
tg = [e for e in ev if e[1] == "target" and e[0] > tb]
print("meminfo writes in 4 s before burst: %d; target writes before: %d" % (len([e for e in ev if e[1]=="meminfo" and 0.3 < e[0] < tb]), len([e for e in ev if e[1]=="target" and 0.3 < e[0] < tb])))
up = [e for e in [x for x in ev if x[1]=='target' and x[0] > tb] if e[2].isdigit() and int(e[2]) > pre[3] + 20000]
tg = [e for e in ev if e[1] == 'target' and e[0] > tb]
big = [e for e in mi if e[2].isdigit() and int(e[2]) > pre[1] + 30000]
if big: print("DETECT: first meminfo write > before+30MB: +%.0f ms (value +%d kB)" % ((big[0][0] - tb) * 1e3, int(big[0][2]) - pre[1]))
if big and up: print("REACT: dom0 target raise after that write: +%.0f ms" % ((up_t(tg, big[0][0]) - big[0][0]) * 1e3))
if mi: print("first meminfo write after burst start: +%.0f ms (value %s, +%d kB vs before)" % ((mi[0][0] - tb) * 1e3, mi[0][2], int(mi[0][2]) - pre[1]))
print("meminfo writes during burst+hold: %d" % len([e for e in mi if e[0] < tf]))
up = [e for e in tg if e[2].isdigit() and int(e[2]) > pre[3] + 20000]
if up: print("first target raise (> +20 MB) after burst start: +%.0f ms (target %s, +%d kB)" % ((up[0][0] - tb) * 1e3, up[0][2], int(up[0][2]) - pre[3]))
cu = [r for r in rows if r[0] > tb and r[2] > pre[2] + 20000]
if cu: print("current_kb first > +20 MB: +%.0f ms" % ((cu[0][0] - tb) * 1e3))
mx = max(rows, key=lambda r: r[2]); print("max current_kb %d at +%.0f ms (+%d kB)" % (mx[2], (mx[0] - tb) * 1e3, mx[2] - pre[2]))
lo = min((r for r in rows if tb < r[0] < tf), key=lambda r: r[4]); print("min MemFree during burst+hold: %d kB at +%.0f ms; swap then %d (before %d)" % (lo[4], (lo[0] - tb) * 1e3, lo[6], pre[6]))
print("samples: %d (%.1f ms avg)" % (len(rows), 1e3 * rows[-1][0] / len(rows)))
