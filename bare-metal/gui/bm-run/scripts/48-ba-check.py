import re
import sys

LOG = sys.argv[1]


def windows(path):
    cur, ws = None, []
    for line in open(path, errors="replace"):
        m = re.match(r"^WINDOW mode=(\S+) workload=(\S+) variant=(\S+) tag=(\S+) start=(\S+)", line)
        if m:
            cur = {"wl": m[2], "v": m[3], "tag": m[4], "start": m[5]}
            ws.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^DRIVER xorg_pid=\d+ .*loaded_sha256=([0-9a-f]{8}).* match=(\S+) via=(\S+)", line)
        if m:
            cur["drv"] = "%s %s %s" % (m[1], m[2], m[3])
        m = re.match(r"^XTICKS xorg_pid=\d+ clk_tck=\d+ t0=([\d.]+) utime0=(\d+) stime0=(\d+) t1=([\d.]+) utime1=(\d+) stime1=(\d+)", line)
        if m:
            dt = float(m[4]) - float(m[1])
            u, s = int(m[5]) - int(m[2]), int(m[6]) - int(m[3])
            cur.update(t0=float(m[1]), xu=u, xs=s, xcpu=round(100.0 * (u + s) / 100 / dt, 2))
        m = re.match(r"^ABMEAS \S+: .*\| (\d+) new gntalloc mappings seen", line)
        if m:
            cur["seen"] = int(m[1])
        m = re.match(r"^WORK workload=\S+ pid=\S+ frames0=(\d+) frames1=(\d+) t0=([\d.]+) t1=([\d.]+)", line)
        if m:
            cur["frames"] = int(m[2]) - int(m[1])
        m = re.match(r"^DOM0 dt=([\d.]+)s (.*)$", line)
        if m:
            dt = float(m[1])
            for part in m[2].split(" | "):
                p = re.match(r"(\S+) usr=([\d.]+)% sys=([\d.]+)% cs/s=(\d+)", part)
                if p:
                    cur[p[1]] = (round(float(p[2]) + float(p[3]), 2), round((float(p[2]) + float(p[3])) / 100 * dt * 100, 1), int(p[4]))
        m = re.match(r"^VISIBLE (.*)$", line)
        if m:
            c = re.search(r"colours=(\d+)", m[1])
            cur["vis"] = int(c[1]) if c else None
    return ws


ws = windows(LOG)
for w in ws:
    print("%-24s start=%s drv=%s xorg ticks u=%s s=%s cpu=%s%% seen=%s frames=%s dom0-Xorg(%%,ticks,cs/s)=%s guid=%s visible=%s" % (
        w["tag"], w["start"], w.get("drv"), w.get("xu"), w.get("xs"), w.get("xcpu"), w.get("seen"), w.get("frames"),
        w.get("dom0-Xorg"), w.get("qubes-guid"), w.get("vis")))
for v in ("stock", "patched"):
    sel = [w for w in ws if w["v"] == v and "dom0-Xorg" in w and "xcpu" in w]
    if not sel:
        continue
    d0 = [w["dom0-Xorg"][0] for w in sel]
    gd = [w["qubes-guid"][0] for w in sel]
    xc = [w["xcpu"] for w in sel]
    print("%-7s n=%d qube Xorg %% %s mean %.2f | dom0 Xorg %% %s mean %.2f | guid %% %s mean %.2f" % (
        v, len(sel), xc, sum(xc) / len(xc), d0, sum(d0) / len(d0), gd, sum(gd) / len(gd)))
