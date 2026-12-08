import os, socket, sys, time
# tcpx.py recv PORT N        -> accepts N connections sequentially, prints bytes, seconds and VM CPU use
# tcpx.py send HOST PORT MIB -> sends MIB MiB, prints throughput and VM CPU use
BUF = 1 << 20
HZ = os.sysconf('SC_CLK_TCK')


def cpu():
    return list(map(int, open('/proc/stat').readline().split()[1:9]))


def fmt(a, b, dt):
    d = [(y - x) / HZ for x, y in zip(a, b)]
    busy = d[0] + d[1] + d[2] + d[5] + d[6]
    return 'vmcpu_s=%.2f (usr %.2f sys %.2f irq %.2f softirq %.2f steal %.2f) = %.0f%% of 1 vCPU' % (
        busy, d[0] + d[1], d[2], d[5], d[6], d[7], 100.0 * busy / dt)


if sys.argv[1] == 'recv':
    port = int(sys.argv[2]); n = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('0.0.0.0', port)); s.listen(4)
    buf = bytearray(BUF); mv = memoryview(buf)
    for _ in range(n):
        c, _a = s.accept(); tot = 0; t0 = time.time(); c0 = cpu()
        while True:
            k = c.recv_into(mv, BUF, socket.MSG_WAITALL)
            if not k:
                break
            tot += k
        c.sendall(b'x'); c.close()
        dt = time.time() - t0
        print('recv %d MiB in %.2fs; %s' % (tot >> 20, dt, fmt(c0, cpu(), dt)), flush=True)
else:
    host, port, mb = sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    data = b'\0' * BUF
    c = socket.create_connection((host, port))
    t0 = time.time(); c0 = cpu()
    for _ in range(mb):
        c.sendall(data)
    c.shutdown(socket.SHUT_WR)
    c.recv(1)
    dt = time.time() - t0
    print('sent %d MiB in %.2fs = %.0f Mbit/s; %s' % (mb, dt, mb * 8 * 1.048576 / dt, fmt(c0, cpu(), dt)), flush=True)
