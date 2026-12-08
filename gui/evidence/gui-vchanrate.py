import sys, struct, time
pid = sys.argv[1]; dur = float(sys.argv[2])
ctl = None
for line in open(f'/proc/{pid}/maps'):
    if line.rstrip().endswith('/dev/xen/gntalloc'):
        p = line.split(); a, b = (int(x, 16) for x in p[0].split('-'))
        with open(f'/proc/{pid}/mem', 'rb') as m:
            m.seek(a); d = m.read(24)
        lc, lp, rc, rp, lo, ro, cl, sl, cn, sn = struct.unpack('<IIIIHHBBBB', d)
        if lo in (10, 11, 12, 13, 14, 15, 16) and ro in (10, 11, 12, 13, 14, 15, 16) and b - a == 4096:
            ctl = a; print(f'ctl page {p[0]} off={p[2]} left_order={lo} right_order={ro} cli_live={cl} srv_live={sl}')
            break
def rd():
    with open(f'/proc/{pid}/mem', 'rb') as m:
        m.seek(ctl); return struct.unpack('<IIII', m.read(16))
a = rd(); t0 = time.time(); time.sleep(dur); b = rd(); dt = time.time() - t0
d = lambda x, y: (y - x) & 0xffffffff
print(f'dt={dt:.1f}s server->client (right.prod) bytes/s={d(a[3], b[3])/dt:.0f}  client->server (left.prod) bytes/s={d(a[1], b[1])/dt:.0f}')
print(f'  => if all MSG_SHMIMAGE (28 B): {d(a[3], b[3])/dt/28:.0f} msgs/s')
