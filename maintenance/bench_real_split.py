#!/usr/bin/python3
"""Run the real qubes.backup Backup._split_and_send + SendWorker (from TREE)
on a producer pipeline, with the real scrypt (passphrase via pty, as qubesd
does). SCRYPT_MAXMEM adds `-M` to emulate dom0's memory limit.
Usage: bench_real_split.py TREE 'PRODUCER | COMPRESSOR'
"""
import asyncio
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest.mock

sys.path.insert(0, sys.argv[1])
import qubes.backup  # noqa: E402

PIDS = set()
MAX = {"scrypt_rss": 0, "tmp": 0}
orig_launch = qubes.backup.launch_proc_with_pty


async def launch_with_maxmem(args, *a, **kw):
    args = list(args)
    if args[:2] == ["scrypt", "enc"] and os.environ.get("SCRYPT_MAXMEM"):
        args[2:2] = ["-M", os.environ["SCRYPT_MAXMEM"]]
    p, pty = await orig_launch(args, *a, **kw)
    if args[0] == "scrypt":
        PIDS.add(p.pid)
    return p, pty


def sampler(stop, tmpdir):
    while not stop.is_set():
        tot = 0
        for pid in list(PIDS):
            try:
                with open("/proc/%d/status" % pid) as f:
                    for ln in f:
                        if ln.startswith("VmRSS:"):
                            tot += int(ln.split()[1])
            except OSError:
                PIDS.discard(pid)
        MAX["scrypt_rss"] = max(MAX["scrypt_rss"], tot)
        used = 0
        for root, _, files in os.walk(tmpdir):
            for fn in files:
                try:
                    used += os.path.getsize(os.path.join(root, fn))
                except OSError:
                    pass
        MAX["tmp"] = max(MAX["tmp"], used)
        time.sleep(0.05)


async def main():
    tmpdir = tempfile.mkdtemp(prefix="pbm-real-", dir="/dev/shm")
    stop = threading.Event()
    th = threading.Thread(target=sampler, args=(stop, tmpdir), daemon=True)
    th.start()
    try:
        backup = qubes.backup.Backup(unittest.mock.Mock(), [],
                                     passphrase=b"bench")
        backup.tmpdir = tmpdir
        t0 = time.monotonic()
        prod = await asyncio.create_subprocess_shell(
            sys.argv[2], stdout=subprocess.PIPE)
        qlen = getattr(qubes.backup, "SEND_QUEUE_LENGTH", 10)
        queue = asyncio.Queue(qlen)
        devnull = open(os.devnull, "wb")
        sender = asyncio.ensure_future(
            qubes.backup.SendWorker(queue, tmpdir, devnull).run())
        base = os.path.join(tmpdir, "vm1", "private.img")
        os.makedirs(os.path.dirname(base))
        await backup._split_and_send(prod.stdout, base, queue)
        await prod.wait()
        await queue.put(qubes.backup.QUEUE_FINISHED)
        await sender
        t1 = time.monotonic()
    finally:
        stop.set()
        th.join()
        shutil.rmtree(tmpdir)
    ru = resource.getrusage(resource.RUSAGE_SELF)
    print(f"tree={os.path.basename(os.path.dirname(sys.argv[1].rstrip('/')))}"
          f" wall={t1-t0:6.1f}s qubesd_like_maxrss={ru.ru_maxrss/1024:5.0f}MiB"
          f" max_sum_scrypt_rss={MAX['scrypt_rss']/2**20:5.2f}GiB"
          f" max_tmpdir={MAX['tmp']/2**20:5.0f}MiB", flush=True)


with unittest.mock.patch("qubes.backup.launch_proc_with_pty",
                         launch_with_maxmem):
    asyncio.run(main())
