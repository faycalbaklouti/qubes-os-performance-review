import os, sys, time
fm = os.open("/proc/meminfo", os.O_RDONLY)
fc = os.open("/sys/devices/system/xen_memory/xen_memory0/info/current_kb", os.O_RDONLY)
dur = float(sys.argv[1]); out = open(sys.argv[2], "w"); t0 = time.monotonic()
while True:
    t = time.monotonic() - t0
    if t > dur: break
    d = {}
    for line in os.pread(fm, 2048, 0).decode().splitlines()[:18]:
        k, v = line.split(":"); d[k] = int(v.split()[0])
    cur = int(os.pread(fc, 32, 0))
    out.write("%d %d %d %d %d %d %d %d\n" % (t * 1e6, d["MemTotal"], d["MemFree"], d["Buffers"], d["Cached"], d["SwapTotal"], d["SwapFree"], cur))
    time.sleep(0.02)
