import os, subprocess, sys, time
# nvp-cpu.py SENDCPU RECVCPU cmd... : run cmd, report per-CPU busy seconds on the two CPUs during the run
HZ = os.sysconf('SC_CLK_TCK')
cpus = [int(sys.argv[1]), int(sys.argv[2])]


def busy():
    r = {}
    for l in open('/proc/stat'):
        f = l.split()
        if f[0].startswith('cpu') and f[0] != 'cpu':
            n = int(f[0][3:])
            if n in cpus:
                v = list(map(int, f[1:9]))
                r[n] = (v[0] + v[1] + v[2] + v[5] + v[6], v[6], v[7])  # busy, softirq, steal
    return r


b0 = busy(); t0 = time.time()
out = subprocess.run(sys.argv[3:], capture_output=True, text=True).stdout.strip()
dt = time.time() - t0; b1 = busy()
mib = int(sys.argv[-1])
s = (b1[cpus[0]][0] - b0[cpus[0]][0]) / HZ
r = (b1[cpus[1]][0] - b0[cpus[1]][0]) / HZ
si = (b1[cpus[0]][1] - b0[cpus[0]][1]) / HZ
st = (b1[cpus[0]][2] - b0[cpus[0]][2] + b1[cpus[1]][2] - b0[cpus[1]][2]) / HZ
gib = mib / 1024.0
mbit = mib * 8 * 1.048576 / dt
print('Mbit/s=%.0f sendCPU_s=%.2f (softirq %.2f) recvCPU_s=%.2f steal_s=%.2f total_cpu_s_per_GiB=%.2f | %s' % (
    mbit, s, si, r, st, (s + r) / gib, out.split(';')[0]))
