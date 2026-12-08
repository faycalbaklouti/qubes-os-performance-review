#!/usr/bin/python3
# Userspace Xen block frontend for adversarial tests of a xen-blkback that runs
# in a THROWAWAY backend qube (never against dom0's disks: it only drives the
# one vbd whose backend-id is the throwaway backend, with blkfront unbound).
# Uses /dev/xen/{xenbus,gntalloc,evtchn}; x86_64 blkif ABI, 1-page rings.
import fcntl, mmap, os, struct, sys, time

PAGE = 4096
RING = 32            # (4096 - 64) / 112 rounded down to a power of two
ENT = 112


def _IOC(t, nr, size):
    return (size << 16) | (ord(t) << 8) | nr


GNTALLOC_ALLOC = _IOC('G', 5, 24)
EVT_BIND_UNBOUND = _IOC('E', 2, 4)
EVT_NOTIFY = _IOC('E', 4, 4)
XS_DIRECTORY, XS_READ, XS_WRITE, XS_RM, XS_ERROR = 1, 2, 11, 13, 16
T0 = time.time()


def log(msg):
    print('[uf %7.3f up=%s] %s' % (time.time() - T0, open('/proc/uptime').read().split()[0], msg), flush=True)


class XS:
    def __init__(self):
        self.fd = os.open('/dev/xen/xenbus', os.O_RDWR)
        self.rid = 0

    def _talk(self, typ, payload):
        self.rid += 1
        os.write(self.fd, struct.pack('<IIII', typ, self.rid, 0, len(payload)) + payload)
        hdr = b''
        while len(hdr) < 16:
            hdr += os.read(self.fd, 16 - len(hdr))
        rtyp, _, _, ln = struct.unpack('<IIII', hdr)
        body = b''
        while len(body) < ln:
            body += os.read(self.fd, ln - len(body))
        if rtyp == XS_ERROR:
            raise OSError(body.rstrip(b'\0').decode())
        return body

    def read(self, path, default=None):
        try:
            return self._talk(XS_READ, path.encode() + b'\0').decode()
        except OSError:
            return default

    def write(self, path, val):
        self._talk(XS_WRITE, path.encode() + b'\0' + str(val).encode())

    def rm(self, path):
        try:
            self._talk(XS_RM, path.encode() + b'\0')
        except OSError:
            pass

    def ls(self, path):
        try:
            return [x.decode() for x in self._talk(XS_DIRECTORY, path.encode() + b'\0').split(b'\0') if x]
        except OSError:
            return []


class Ring:
    def __init__(self, be, ndata):
        self.be = be
        self.gfd = os.open('/dev/xen/gntalloc', os.O_RDWR)
        self.efd = os.open('/dev/xen/evtchn', os.O_RDWR)
        refs, self.ring = self.galloc(1)
        self.ring_ref = refs[0]
        self.ring[0:16] = struct.pack('<IIII', 0, 1, 0, 1)
        self.port = fcntl.ioctl(self.efd, EVT_BIND_UNBOUND, bytearray(struct.pack('<I', be)))
        self.grefs, self.data = self.galloc(ndata)
        self.rsp_cons = 0
        self.nid = 1

    def galloc(self, n):
        buf = bytearray(struct.pack('<HHIQ', self.be, 1, n, 0) + b'\0' * (4 * n + 8))
        fcntl.ioctl(self.gfd, GNTALLOC_ALLOC, buf)
        index = struct.unpack_from('<Q', buf, 8)[0]
        refs = list(struct.unpack_from('<%dI' % n, buf, 16))
        m = mmap.mmap(self.gfd, n * PAGE, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=index)
        return refs, m

    def req_prod(self):
        return struct.unpack_from('<I', self.ring, 0)[0]

    def rsp_prod(self):
        return struct.unpack_from('<I', self.ring, 8)[0]

    def submit(self, op, sector, pages):
        rp = self.req_prod()
        off = 64 + (rp % RING) * ENT
        rid = self.nid
        self.nid += 1
        b = struct.pack('<BBHIQQ', op, len(pages), 0, 0, rid, sector)
        for p in pages:
            b += struct.pack('<IBBH', self.grefs[p], 0, 7, 0)
        self.ring[off:off + ENT] = b.ljust(ENT, b'\0')
        struct.pack_into('<I', self.ring, 0, (rp + 1) & 0xffffffff)
        return rid

    def notify(self):
        fcntl.ioctl(self.efd, EVT_NOTIFY, bytearray(struct.pack('<I', self.port)))

    def reap(self):
        got = []
        rp = self.rsp_prod()
        while self.rsp_cons != rp:
            off = 64 + (self.rsp_cons % RING) * ENT
            rid, _, st = struct.unpack_from('<QBxh', self.ring, off)
            got.append((rid, st))
            self.rsp_cons = (self.rsp_cons + 1) & 0xffffffff
        return got

    def wait(self, n, timeout=10.0):
        got = []
        end = time.time() + timeout
        while len(got) < n and time.time() < end:
            got += self.reap()
            if len(got) < n:
                time.sleep(0.0003)
        return got

    def rw(self, op, sector, pages, timeout=10.0):
        self.submit(op, sector, pages)
        self.notify()
        got = self.wait(1, timeout)
        return bool(got) and got[0][1] == 0

    def close(self):
        for m in (self.ring, self.data):
            try:
                m.close()
            except (BufferError, ValueError):
                pass
        os.close(self.gfd)
        os.close(self.efd)


class Front:
    def __init__(self):
        self.xs = XS()
        self.dev = None
        for d in self.xs.ls('device/vbd'):
            be = self.xs.read('device/vbd/%s/backend-id' % d)
            if be and be != '0':
                self.dev, self.be = 'device/vbd/' + d, int(be)
        if not self.dev:
            sys.exit('no vbd with a non-dom0 backend')
        self.bpath = self.xs.read(self.dev + '/backend')
        self.rings = []
        log('device %s backend dom %d %s' % (self.dev, self.be, self.bpath))

    def bstate(self):
        return self.xs.read(self.bpath + '/state', '?')

    def fstate(self, s):
        self.xs.write(self.dev + '/state', s)

    def wait_b(self, want, timeout=15.0):
        end = time.time() + timeout
        while time.time() < end:
            s = self.bstate()
            if s in want:
                return s
            time.sleep(0.003)
        return 'TIMEOUT(%s)' % self.bstate()

    def connect(self, nrings, ndata=16, persistent=1):
        t = time.time()
        if self.bstate() != '2':
            self.fstate(1)
            s = self.wait_b('2')
            if s != '2':
                log('backend did not reach InitWait: %s' % s)
                return False
        for k in ['ring-ref', 'event-channel', 'multi-queue-num-queues'] + \
                ['queue-%d' % i for i in range(8)]:
            self.xs.rm(self.dev + '/' + k)
        self.rings = [Ring(self.be, ndata) for _ in range(nrings)]
        if nrings == 1:
            self.xs.write(self.dev + '/ring-ref', self.rings[0].ring_ref)
            self.xs.write(self.dev + '/event-channel', self.rings[0].port)
        else:
            self.xs.write(self.dev + '/multi-queue-num-queues', nrings)
            for i, r in enumerate(self.rings):
                self.xs.write(self.dev + '/queue-%d/ring-ref' % i, r.ring_ref)
                self.xs.write(self.dev + '/queue-%d/event-channel' % i, r.port)
        self.xs.write(self.dev + '/protocol', 'x86_64-abi')
        self.xs.write(self.dev + '/feature-persistent', persistent)
        self.fstate(3)
        s = self.wait_b('45')
        if s != '4':
            self.last_fail = s
            return False
        self.fstate(4)
        self.t_connect = time.time() - t
        return True

    def disconnect(self):
        self.fstate(5)
        self.wait_b('56')
        self.fstate(6)
        s = self.wait_b('6')
        for r in self.rings:
            r.close()
        self.rings = []
        return s == '6'

    def verify(self, tag):
        ok = True
        for i, r in enumerate(self.rings):
            pat = os.urandom(PAGE)
            r.data[0:PAGE] = pat
            r.data[PAGE:2 * PAGE] = b'\0' * PAGE
            sec = 1024 + i * 4096 + (tag % 64) * 8
            w = r.rw(1, sec, [0])
            rd = r.rw(0, sec, [1])
            if not (w and rd and r.data[PAGE:2 * PAGE] == pat):
                ok = False
                log('VERIFY FAIL ring %d w=%s r=%s' % (i, w, rd))
        return ok


def sc_cycle(f, n, idle):
    good = bad = 0
    tmax = 0.0
    for c in range(n):
        nr = 1 + (c % 2)
        if c % 5 == 4:
            nr = 4          # more queues than the backend allows (2 vCPUs): must be refused
        if not f.connect(nr):
            if nr == 4:
                good += 1
                if c == 4:
                    log('cycle %d: %d rings refused as expected, backend state %s' % (c, nr, f.bstate()))
            else:
                bad += 1
                log('cycle %d: connect with %d rings FAILED (%s)' % (c, nr, getattr(f, 'last_fail', '?')))
            for r in f.rings:
                r.close()
            f.rings = []
            f.fstate(5)
            time.sleep(0.05)
            f.fstate(6)
            f.wait_b('6', 5)
            continue
        tmax = max(tmax, f.t_connect)
        ok = f.verify(c)
        d = f.disconnect()
        if ok and d and nr != 4:
            good += 1
        else:
            bad += 1
            log('cycle %d: rings=%d verify=%s disconnect=%s' % (c, nr, ok, d))
    log('CYCLE RESULT: %d cycles, good=%d bad=%d, slowest connect %.3fs' % (n, good, bad, tmax))
    if idle:
        ok = f.connect(2) and f.verify(1)
        log('final connect with 2 rings: %s; holding idle %ds with grants mapped' % (ok, idle))
        time.sleep(idle)
        log('after hold verify: %s' % f.verify(2))
        log('disconnect: %s' % f.disconnect())


def sc_stagger(f, ngr, gap_ms, hold):
    if not f.connect(1, ndata=ngr):
        sys.exit('connect failed')
    r = f.rings[0]
    okc = 0
    log('stagger: %d single-page reads, one new grant each, %d ms apart' % (ngr, gap_ms))
    for i in range(ngr):
        okc += r.rw(0, 2048 + 8 * i, [i])
        time.sleep(gap_ms / 1000.0)
    log('stagger: requests ok=%d/%d; now idle for %ds' % (okc, ngr, hold))
    time.sleep(hold)
    log('stagger: disconnect %s' % f.disconnect())


def sc_stall(f, hold):
    if not f.connect(2, ndata=128):
        sys.exit('connect failed')
    sent = 0
    for i, r in enumerate(f.rings):
        for q in range(16):
            r.submit(1, 8192 + i * 16384 + q * 64, list(range(q * 8, q * 8 + 8)))
            sent += 1
        r.notify()
    log('stall: sent %d write requests (8 pages each) on 2 rings; frontend now stops: no response is read, no event sent, for %ds' % (sent, hold))
    time.sleep(hold)
    log('stall: backend produced responses: %s of 16 per ring (never consumed)' % [r.rsp_prod() for r in f.rings])
    log('stall: exiting WITHOUT closing the device (simulated frontend crash)')
    os._exit(0)


def sc_bogus(f, hold):
    if f.bstate() == '4':
        log('bogus: device still connected from the crashed frontend; closing it first')
        f.fstate(5)
        f.wait_b('56')
        f.fstate(6)
        log('bogus: backend state after close: %s' % f.wait_b('6'))
    if not f.connect(1):
        sys.exit('connect failed')
    r = f.rings[0]
    log('bogus: connected with 1 ring, verify before: %s' % f.verify(3))
    struct.pack_into('<I', r.ring, 0, (r.req_prod() + 1000) & 0xffffffff)
    r.notify()
    log('bogus: wrote req_prod = +1000 (ring has %d slots) and notified; holding %ds' % (RING, hold))
    time.sleep(hold)
    before = r.rsp_prod()
    r.notify()
    time.sleep(1)
    log('bogus: responses after the bogus index: %d (0 = ring processing halted)' % (r.rsp_prod() - before))
    log('bogus: disconnect: %s' % f.disconnect())
    ok = f.connect(2) and f.verify(4)
    log('bogus: reconnect with 2 rings + verified I/O: %s' % ok)
    log('bogus: final disconnect: %s' % f.disconnect())


def sc_flood(f):
    if not f.connect(2, ndata=64):
        sys.exit('connect failed')
    log('flood: 2 rings, continuous 8-page writes until the qube is killed')
    n = 0
    tl = time.time()
    while True:
        for i, r in enumerate(f.rings):
            n += len(r.reap())
            while ((r.req_prod() - r.rsp_cons) & 0xffffffff) < RING - 1:
                q = r.nid % 8
                r.submit(1, 8192 + i * 16384 + q * 64, list(range(q * 8, q * 8 + 8)))
            r.notify()
        if time.time() - tl > 2:
            tl = time.time()
            log('flood: %d responses so far' % n)
        time.sleep(0.0002)


if __name__ == '__main__':
    f = Front()
    a = sys.argv[1:]
    if a[0] == 'cycle':
        sc_cycle(f, int(a[1]), int(a[2]))
    elif a[0] == 'stagger':
        sc_stagger(f, int(a[1]), int(a[2]), int(a[3]))
    elif a[0] == 'stall':
        sc_stall(f, int(a[1]))
    elif a[0] == 'bogus':
        sc_bogus(f, int(a[1]))
    elif a[0] == 'flood':
        sc_flood(f)
