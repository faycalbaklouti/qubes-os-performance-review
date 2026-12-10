import re

OUT = "./results/root_perf2bm-dom0"


def windows(path):
    cur, ws = None, []
    for line in open(path, errors="replace"):
        m = re.match(r"^WINDOW mode=(\S+) workload=(\S+) variant=(\S+) tag=(\S+)", line)
        if m:
            cur = {"wl": m[2], "v": m[3], "tag": m[4]}
            ws.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^XTICKS xorg_pid=\d+ clk_tck=\d+ t0=([\d.]+) utime0=(\d+) stime0=(\d+) t1=([\d.]+) utime1=(\d+) stime1=(\d+)", line)
        if m:
            cur.update(t0=float(m[1]), pre=int(m[2]) + int(m[3]), x=int(m[5]) + int(m[6]) - int(m[2]) - int(m[3]))
        m = re.match(r"^DOM0 dt=([\d.]+)s (.*)$", line)
        if m:
            dt = float(m[1])
            for part in m[2].split(" | "):
                p = re.match(r"(\S+) usr=([\d.]+)% sys=([\d.]+)% cs/s=(\d+)", part)
                if p:
                    ticks = round((float(p[2]) + float(p[3])) / 100 * dt * 100, 1)
                    cur[p[1]] = (float(p[2]), float(p[3]), ticks, int(p[4]))
    return ws


e2e = windows(OUT + "/ab-e2e.log")
print("== e2e t0 spacing (previous window's t0 to this window's t0), by the driver of this window")
for wl in ("idle", "term", "gtkimg", "browser"):
    sel = [w for w in e2e if w["wl"] == wl]
    into = {"stock": [], "patched": []}
    for prev, cur in zip(sel, sel[1:]):
        into[cur["v"]].append(round(cur["t0"] - prev["t0"], 3))
    print("%-7s into patched %s | into stock %s" % (wl, into["patched"], into["stock"]))
print("== e2e dom0 processes per window: (usr %, sys %, ticks, cs/s)")
for wl in ("idle", "term", "gtkimg", "browser"):
    for v in ("stock", "patched"):
        sel = [w for w in e2e if w["wl"] == wl and w["v"] == v]
        print("%-7s %-7s dom0-Xorg %s | qubes-guid %s" % (wl, v, [w.get("dom0-Xorg") for w in sel], [w.get("qubes-guid") for w in sel]))
print("== Xorg ticks before t0 (start-up + 30 s warm-up, no polling) and in the window")
for wl in ("term", "gtkimg"):
    for v in ("stock", "patched"):
        sel = [w for w in e2e if w["wl"] == wl and w["v"] == v]
        print("e2e %-7s %-7s pre-t0 %s | window %s" % (wl, v, [w["pre"] for w in sel], [w["x"] for w in sel]))
priv = windows(OUT + "/ab-private.log")
for v in ("stock", "patched"):
    sel = [w for w in priv if w["wl"] == "browser" and w["v"] == v]
    print("private browser %-7s Xorg ticks %s" % (v, [w["x"] for w in sel]))
