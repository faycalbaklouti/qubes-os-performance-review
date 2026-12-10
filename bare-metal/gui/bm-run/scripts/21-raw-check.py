import re
import sys
from datetime import datetime, timezone

OUT = "./results/root_perf2bm-dom0"


def windows(path):
    cur, ws = None, []
    for line in open(path, errors="replace"):
        m = re.match(r"^WINDOW mode=(\S+) workload=(\S+) variant=(\S+) tag=(\S+) start=(\S+)", line)
        if m:
            cur = {"mode": m[1], "wl": m[2], "v": m[3], "tag": m[4],
                   "start": datetime.strptime(m[5], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()}
            ws.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^XTICKS xorg_pid=\d+ clk_tck=(\d+) t0=([\d.]+) utime0=(\d+) stime0=(\d+) t1=([\d.]+) utime1=(\d+) stime1=(\d+)", line)
        if m:
            cur.update(t0=float(m[2]), t1=float(m[5]), du=int(m[6]) - int(m[3]), ds=int(m[7]) - int(m[4]))
        m = re.match(r"^ABMEAS \S+: .*\| terminal usr\+sys=([\d.]+)% \| (\d+) new gntalloc mappings seen(?:, index advance ([\d.]+) MB/s)?", line)
        if m:
            cur.update(term=float(m[1]), seen=int(m[2]), mbs=float(m[3]) if m[3] else 0.0)
        m = re.match(r"^WORK workload=\S+ pid=\S+ frames0=(\S+) frames1=(\S+)", line)
        if m and m[1].isdigit() and m[2].isdigit():
            cur["frames"] = int(m[2]) - int(m[1])
        m = re.match(r"^DOM0 dt=[\d.]+s dom0-Xorg usr=([\d.]+)% sys=([\d.]+)%", line)
        if m:
            cur["d0x"] = round(float(m[1]) + float(m[2]), 2)
    return ws


for mode in ("e2e", "private"):
    ws = windows("%s/ab-%s.log" % (OUT, mode))
    print("## %s: %d windows" % (mode, len(ws)))
    for wl in ("idle", "term", "gtkimg", "browser"):
        for v in ("stock", "patched"):
            sel = [w for w in ws if w["wl"] == wl and w["v"] == v]
            prep = [round(w["t0"] - w["start"] - 30, 2) for w in sel]
            print("%-7s %-7s user ticks %s kernel ticks %s | client CPU %s | seen %s | MB/s %s | frames %s | dom0 Xorg %s | prep s %s (mean %.2f) | window s %s" % (
                wl, v, [w["du"] for w in sel], [w["ds"] for w in sel], [w["term"] for w in sel], [w["seen"] for w in sel],
                [w["mbs"] for w in sel], [w.get("frames") for w in sel], [w.get("d0x") for w in sel], prep,
                sum(prep) / len(prep), [round(w["t1"] - w["t0"], 2) for w in sel]))
sys.stdout.flush()
