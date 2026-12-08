import sys, time
pids = sys.argv[2:]; dur = float(sys.argv[1])
def rd(pid):
    d = {}
    for l in open(f'/proc/{pid}/io'):
        k, v = l.split(':'); d[k] = int(v)
    st = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
    d['utime'] = int(st[11]); d['stime'] = int(st[12]); d['minflt'] = int(st[7])
    vol = nv = 0
    import os
    for t in os.listdir(f'/proc/{pid}/task'):
        for l in open(f'/proc/{pid}/task/{t}/status'):
            if l.startswith('voluntary_ctxt'): vol += int(l.split()[1])
            if l.startswith('nonvoluntary_ctxt'): nv += int(l.split()[1])
    d['vcsw'] = vol; d['nvcsw'] = nv
    return d
a = {p: rd(p) for p in pids}; t0 = time.time(); time.sleep(dur); b = {p: rd(p) for p in pids}; dt = time.time() - t0
for p in pids:
    comm = open(f'/proc/{p}/comm').read().strip()
    r = {k: (b[p][k] - a[p][k]) / dt for k in b[p]}
    print(f'{p} {comm:14s} usr={r["utime"]:.1f}% sys={r["stime"]:.1f}% vcsw/s={r["vcsw"]:.0f} nvcsw/s={r["nvcsw"]:.0f} syscr/s={r["syscr"]:.0f} syscw/s={r["syscw"]:.0f} rchar/s={r["rchar"]:.0f} wchar/s={r["wchar"]:.0f} minflt/s={r["minflt"]:.0f}')
