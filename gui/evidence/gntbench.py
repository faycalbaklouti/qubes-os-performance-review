# Microbenchmark: cost of a per-frame temporary pixmap allocated through gntalloc (what the Qubes
# dummy driver does today for EVERY pixmap) vs through malloc (what fbCreatePixmap would do).
import ctypes, time, resource, sys
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3274      # pages (13.4 MB = observed per-frame pixmap)
IT = int(sys.argv[2]) if len(sys.argv) > 2 else 30
DOM = int(sys.argv[3]) if len(sys.argv) > 3 else 0        # GUI domain (dom0)
g = ctypes.CDLL('libxengnttab.so.1'); c = ctypes.CDLL('libc.so.6')
g.xengntshr_open.restype = ctypes.c_void_p; g.xengntshr_open.argtypes = [ctypes.c_void_p, ctypes.c_uint]
g.xengntshr_share_pages.restype = ctypes.c_void_p
g.xengntshr_share_pages.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.POINTER(ctypes.c_uint32), ctypes.c_int]
g.xengntshr_unshare.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
c.malloc.restype = ctypes.c_void_p; c.malloc.argtypes = [ctypes.c_size_t]
c.free.argtypes = [ctypes.c_void_p]; c.memset.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t]
h = g.xengntshr_open(None, 0)
assert h, 'xengntshr_open failed'
refs = (ctypes.c_uint32 * N)()
SZ = N * 4096
def run(name, fn):
    r0 = resource.getrusage(resource.RUSAGE_SELF); t0 = time.perf_counter()
    for _ in range(IT): fn()
    t1 = time.perf_counter(); r1 = resource.getrusage(resource.RUSAGE_SELF)
    print(f'{name:34s} wall={1e3*(t1-t0)/IT:7.3f} ms/frame  user={1e3*(r1.ru_utime-r0.ru_utime)/IT:7.3f} ms  sys={1e3*(r1.ru_stime-r0.ru_stime)/IT:7.3f} ms  minflt/frame={(r1.ru_minflt-r0.ru_minflt)/IT:.0f}')
def gnt(touch):
    def f():
        p = g.xengntshr_share_pages(h, DOM, N, refs, 0)
        assert p
        if touch: c.memset(p, 0x55, SZ)
        g.xengntshr_unshare(h, p, N)
    return f
def mal(touch):
    def f():
        p = c.malloc(SZ)
        if touch: c.memset(p, 0x55, SZ)
        c.free(p)
    return f
mal(True)()  # warm glibc dynamic mmap threshold like a long-running Xorg
print(f'pages={N} ({SZ/1e6:.1f} MB) iterations={IT} grant domid={DOM}')
run('gntalloc share+unshare', gnt(False))
run('gntalloc share+write+unshare', gnt(True))
run('malloc+free (fbCreatePixmap path)', mal(False))
run('malloc+write+free', mal(True))
