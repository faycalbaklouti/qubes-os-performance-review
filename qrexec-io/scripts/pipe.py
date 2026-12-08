#!/usr/bin/python3
# Lab only, root in the throwaway qube: qfile-agent -> socketpair -> qfile-unpacker in the same
# qube (no qrexec, no vchan), to measure the file-copy endpoints alone. The source is a sparse
# file (reads cost no disk I/O), the destination a tmpfs directory (no disk I/O).
# usage: pipe.py VARIANT:LIBDIR[,VARIANT:LIBDIR...] SIZE_MiB ROUNDS [strace]
import os, socket, sys, time, shutil
variants = [v.split(":", 1) for v in sys.argv[1].split(",")]
size = int(sys.argv[2]) << 20
rounds = int(sys.argv[3])
strace = len(sys.argv) > 4 and sys.argv[4] == "strace"
src_dir, dst = "/tmp/qrx-src", "/home/user/QubesIncoming/pbtest"
os.makedirs(src_dir, exist_ok=True)
with open(src_dir + "/big", "wb") as fh:
    fh.truncate(size)
def spawn(argv, sin, sout, env, cwd=None):
    pid = os.fork()
    if pid == 0:
        try:
            if cwd: os.chdir(cwd)
            os.dup2(sin.fileno(), 0); os.dup2(sout.fileno(), 1)
            os.execve(argv[0], argv, env)
        finally:
            os._exit(127)
    return pid
results = {name: [] for name, _ in variants}
for r in range(rounds):
    for name, libdir in (variants[r % len(variants):] + variants[:r % len(variants)]):
        shutil.rmtree(dst, ignore_errors=True); os.makedirs(dst); os.chown(dst, 1000, 1000)
        env = {"PATH": "/usr/bin", "HOME": "/root"}
        if libdir != "-":
            env["LD_LIBRARY_PATH"] = libdir
        # one socketpair per direction, as qrexec gives a service (libqrexec/exec.c)
        d_a, d_b = socket.socketpair()   # data: agent -> unpacker
        s_a, s_b = socket.socketpair()   # status: unpacker -> agent
        pre = []
        if strace:
            pre_u = ["/opt/qrx/strace", "-f", "-c", "-o", "/tmp/qrx-strace-unpacker-%s.txt" % name]
            pre_a = ["/opt/qrx/strace", "-f", "-c", "-o", "/tmp/qrx-strace-agent-%s.txt" % name]
        else:
            pre_u = pre_a = []
        t0 = time.perf_counter()
        pu = spawn(pre_u + ["/usr/lib/qubes/qfile-unpacker", "1000", dst], d_b, s_b, env)
        pa = spawn(pre_a + ["/usr/lib/qubes/qfile-agent", "big"], s_a, d_a, env, cwd=src_dir)
        for x in (d_a, d_b, s_a, s_b): x.close()
        _, sa, rua = os.wait4(pa, 0)
        _, su, ruu = os.wait4(pu, 0)
        dt = time.perf_counter() - t0
        got = os.path.getsize(dst + "/big") if os.path.exists(dst + "/big") else -1
        ok = sa == 0 and su == 0 and got == size
        if not ok: print("FAIL %s: agent status %d unpacker status %d got %d" % (name, sa, su, got), file=sys.stderr)
        results[name].append((dt, rua.ru_utime + rua.ru_stime, ruu.ru_utime + ruu.ru_stime, ok))
        shutil.rmtree(dst, ignore_errors=True)
gib = size / (1 << 30)
print("# %s  %d MiB per transfer, %d rounds, strace=%s" % (time.strftime("%F %T"), size >> 20, rounds, strace))
for name, rs in results.items():
    rs_ok = [x for x in rs if x[3]]
    if not rs_ok:
        print("%-8s all failed" % name); continue
    dts = sorted(x[0] for x in rs_ok); ca = sorted(x[1] for x in rs_ok); cu = sorted(x[2] for x in rs_ok)
    med = lambda v: v[len(v) // 2]
    print("%-8s ok %d/%d  MB/s median %6.0f (min %6.0f max %6.0f)  CPU s/GiB: sender %.2f  receiver %.2f" % (
        name, len(rs_ok), len(rs), size / med(dts) / 1e6, size / dts[-1] / 1e6, size / dts[0] / 1e6,
        med(ca) / gib, med(cu) / gib))
