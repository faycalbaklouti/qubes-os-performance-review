import time, re, sys
D = float(sys.argv[1]); out = open(sys.argv[2], "w")
def rd(p):
    with open(p) as f: return f.read()
X = "/sys/devices/system/xen_memory/xen_memory0/"
def cpu(pid):
    s = rd("/proc/%d/stat" % pid).rsplit(")", 1)[1].split(); return int(s[11]) + int(s[12])
BP, MW = int(sys.argv[3]), int(sys.argv[4])
c0 = (cpu(BP), cpu(MW)); t0 = time.time()
keys = ("MemTotal", "MemFree", "Buffers", "Cached", "SwapTotal", "SwapFree", "SReclaimable", "Shmem", "MemAvailable")
out.write("t target current " + " ".join(keys) + " pcp_pages pcp_high\n")
n = 0
while time.time() - t0 < D:
    t = time.time()
    cur = rd(X + "info/current_kb").strip(); mi = rd("/proc/meminfo"); tgt = rd(X + "target_kb").strip(); zi = rd("/proc/zoneinfo")
    m = dict(re.findall(r"^(\w+):\s+(\d+)", mi, re.M))
    pcp = sum(int(x) for x in re.findall(r"^\s+count:\s+(\d+)", zi, re.M))
    high = sum(int(x) for x in re.findall(r"^\s+high:\s+(\d+)", zi, re.M))
    out.write("%.3f %s %s %s %d %d\n" % (t - t0, tgt, cur, " ".join(m[k] for k in keys), pcp, high))
    n += 1
    time.sleep(max(0, 0.1 - (time.time() - t)))
c1 = (cpu(BP), cpu(MW)); el = time.time() - t0
out.write("# samples %d elapsed %.1f xen-balloon_ticks %d meminfo-writer_ticks %d\n" % (n, el, c1[0] - c0[0], c1[1] - c0[1]))
