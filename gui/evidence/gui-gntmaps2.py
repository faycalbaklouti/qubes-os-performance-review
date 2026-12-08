import sys, time
pid = sys.argv[1]; dur = float(sys.argv[2]); iv = float(sys.argv[3])
def snap():
    s = {}
    with open(f'/proc/{pid}/maps') as f:
        for line in f:
            if line.rstrip().endswith('/dev/xen/gntalloc'):
                p = line.split(); a, b = (int(x, 16) for x in p[0].split('-'))
                s[int(p[2], 16)] = b - a
    return s
first = snap(); t0 = time.time(); newseen = {}; n = 0
while time.time() - t0 < dur:
    time.sleep(iv); s = snap(); n += 1; t = time.time()
    for k, v in s.items():
        if k not in first and k not in newseen: newseen[k] = (t, v)
dt = time.time() - t0
if len(newseen) >= 2:
    ks = sorted(newseen); (t1, v1), (t2, v2) = newseen[ks[0]], newseen[ks[-1]]
    span = t2 - t1
    print(f'samples={n} dt={dt:.1f}s transient mappings seen={len(newseen)}; index advanced {(ks[-1]-ks[0])/4096:.0f} pages in {span:.2f}s => {(ks[-1]-ks[0])/span/1e6:.1f} MB/s = {(ks[-1]-ks[0])/4096/span:.0f} pages/s granted+zeroed+ungranted')
    from collections import Counter
    print('sizes seen (pages:count):', sorted(Counter(v//4096 for _, v in newseen.values()).items(), key=lambda x: -x[1])[:8])
else:
    print('fewer than 2 transient mappings seen', len(newseen))
