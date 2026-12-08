#!/usr/bin/python3
"""Replica of the qubesd backup data path (qubes/backup.py @ upstream main):

  tarwriter (python -m qubes.tarwriter --use-compress-program=FILTER IMG)
    -> qubesd asyncio handle_streams() (400 KiB reads, write() without drain)
    -> one `scrypt enc - chunk.NNN.enc` per 100 MiB chunk (sequential)
    -> SendWorker: `tar -cO --posix -C tmpdir chunk` per chunk -> sink

handle_streams() and the chunk loop are copied from upstream; the only
deviations: the passphrase is handed to scrypt via `--passphrase env:` instead
of a pty (same KDF, same parameters), and the sink is /dev/null.

Modes:
  upstream   - exactly as upstream (next scrypt is started only after the
               previous one exited)
  prespawn   - start the scrypt process of chunk i+1 as soon as the scrypt of
               chunk i has finished its key derivation (detected by the
               first successful drain of its stdin), so the KDF of the next
               chunk overlaps the streaming of the current one; at most one
               KDF runs at a time. Output files and passphrases unchanged.

Usage: bench_pipeline.py MODE FILTER IMG TMPDIR
"""
import asyncio
import os
import resource
import subprocess
import sys
import time

CHUNK = 100 * 1024 * 1024
DRAIN = False
HIGH_WATER = None
PW = "benchmark-passphrase"
BACKUP_ID = "20261208T000000-1"


async def handle_streams(stream_in, stream_out, size_limit=None,
                         progress_callback=None):
    # verbatim from qubes/backup.py (upstream)
    buffer_size = 409600
    bytes_copied = 0
    while True:
        if size_limit:
            to_copy = min(buffer_size, size_limit - bytes_copied)
            if to_copy <= 0:
                return "size_limit"
        else:
            to_copy = buffer_size
        buf = await stream_in.read(to_copy)
        if not buf:
            break
        if callable(progress_callback):
            progress_callback(len(buf))
        stream_out.write(buf)
        bytes_copied += len(buf)
    return None


async def handle_streams_drain(stream_in, stream_out, size_limit=None,
                               progress_callback=None):
    """handle_streams() + `await stream_out.drain()`: bounded buffering."""
    buffer_size = 409600
    bytes_copied = 0
    while True:
        if size_limit:
            to_copy = min(buffer_size, size_limit - bytes_copied)
            if to_copy <= 0:
                return "size_limit"
        else:
            to_copy = buffer_size
        buf = await stream_in.read(to_copy)
        if not buf:
            break
        if callable(progress_callback):
            progress_callback(len(buf))
        stream_out.write(buf)
        await stream_out.drain()
        bytes_copied += len(buf)
    return None


SCRYPT_PIDS = set()
MAX_SCRYPT_RSS = [0]


def rss_sampler(stop):
    import time as _t
    while not stop.is_set():
        tot = 0
        for pid in list(SCRYPT_PIDS):
            try:
                with open("/proc/%d/status" % pid) as f:
                    for ln in f:
                        if ln.startswith("VmRSS:"):
                            tot += int(ln.split()[1])
            except OSError:
                SCRYPT_PIDS.discard(pid)
        MAX_SCRYPT_RSS[0] = max(MAX_SCRYPT_RSS[0], tot)
        _t.sleep(0.05)


async def handle_streams_bounded(stream_in, stream_out, size_limit,
                                 progress_callback, on_consumed):
    """handle_streams() + drain() (buffer bounded by the transport's high-water
    mark); calls on_consumed() once the reader provably consumed data (a
    drain() returned after more than high-water + pipe size + one buffer was
    written), i.e. once scrypt finished its key derivation."""
    buffer_size = 409600
    bytes_copied = 0
    hw = stream_out.transport.get_write_buffer_limits()[1]
    threshold = hw + 65536 + buffer_size
    notified = False
    while True:
        to_copy = min(buffer_size, size_limit - bytes_copied)
        if to_copy <= 0:
            return "size_limit"
        buf = await stream_in.read(to_copy)
        if not buf:
            break
        progress_callback(len(buf))
        stream_out.write(buf)
        await stream_out.drain()
        bytes_copied += len(buf)
        if not notified and bytes_copied > threshold:
            notified = True
            on_consumed()
    return None


async def launch_scrypt(chunkfile, tmpdir):
    pw = "{}!{}!".format(BACKUP_ID, os.path.relpath(chunkfile[:-4], tmpdir))
    env = dict(os.environ, SCRYPT_PW=pw + PW)
    p = await asyncio.create_subprocess_exec(
        "scrypt", "enc", *(["-M", os.environ["SCRYPT_MAXMEM"]]
                           if os.environ.get("SCRYPT_MAXMEM") else []),
        "--passphrase", "env:SCRYPT_PW", "-", chunkfile,
        stdin=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    SCRYPT_PIDS.add(p.pid)
    if HIGH_WATER:
        p.stdin.transport.set_write_buffer_limits(high=HIGH_WATER)
    return p


class Stats:
    max_transport_buf = 0
    kdf_wait = 0.0


async def send_worker(queue, tmpdir):
    while True:
        name = await queue.get()
        if name is None:
            break
        p = await asyncio.create_subprocess_exec(
            "tar", "-cO", "--posix", "-C", tmpdir, name,
            stdout=subprocess.DEVNULL)
        await p.wait()
        if not os.environ.get("KEEP"):
            os.remove(os.path.join(tmpdir, name))


def tbuf(proc):
    tr = proc.stdin.transport
    return tr.get_write_buffer_size()


async def split_and_send_upstream(stream, basename, queue, tmpdir):
    i = 0
    run_error = "size_limit"
    while run_error == "size_limit":
        chunkfile = basename + ".%03d.enc" % i
        i += 1
        scrypt = await launch_scrypt(chunkfile, tmpdir)

        def progress(n, s=scrypt):
            Stats.max_transport_buf = max(Stats.max_transport_buf, tbuf(s))
        run_error = await handle_streams(stream, scrypt.stdin, CHUNK, progress)
        scrypt.stdin.close()
        await scrypt.wait()
        assert scrypt.returncode == 0, (await scrypt.stderr.read())
        await queue.put(os.path.relpath(chunkfile, tmpdir))


async def split_and_send_prespawn(stream, basename, queue, tmpdir):
    i = 0
    run_error = "size_limit"
    nxt = asyncio.ensure_future(launch_scrypt(basename + ".%03d.enc" % i,
                                              tmpdir))
    while run_error == "size_limit":
        chunkfile = basename + ".%03d.enc" % i
        i += 1
        scrypt = await nxt
        nxt = None

        async def spawn_next_after_kdf(cur=scrypt, idx=i):
            # drain() returns once the pipe is being read again, i.e. the
            # current scrypt finished deriving its key
            try:
                await cur.stdin.drain()
            except (ConnectionResetError, BrokenPipeError):
                pass
            return await launch_scrypt(basename + ".%03d.enc" % idx, tmpdir)
        # first write so that drain() has something to wait for
        def progress(n, s=scrypt):
            Stats.max_transport_buf = max(Stats.max_transport_buf, tbuf(s))
        buf = await stream.read(409600)
        if buf:
            scrypt.stdin.write(buf)
            nxt = asyncio.ensure_future(spawn_next_after_kdf())
            hs = handle_streams_drain if DRAIN else handle_streams
            run_error = await hs(stream, scrypt.stdin, CHUNK - len(buf),
                                 progress)
        else:
            run_error = None
        scrypt.stdin.close()
        await scrypt.wait()
        assert scrypt.returncode == 0, (await scrypt.stderr.read())
        await queue.put(os.path.relpath(chunkfile, tmpdir))
    if nxt is not None:
        # stream ended: the pre-spawned process is not needed
        spare = await nxt
        spare.kill()
        await spare.wait()
        spare_file = basename + ".%03d.enc" % i
        if os.path.exists(spare_file):
            os.remove(spare_file)


async def split_and_send_bounded(stream, basename, queue, tmpdir):
    i = 0
    run_error = "size_limit"
    nxt = None
    while run_error == "size_limit":
        chunkfile = basename + ".%03d.enc" % i
        i += 1
        scrypt = await (nxt if nxt is not None else
                        launch_scrypt(chunkfile, tmpdir))
        nxt = None
        spawn = []

        def on_consumed(idx=i):
            spawn.append(asyncio.ensure_future(
                launch_scrypt(basename + ".%03d.enc" % idx, tmpdir)))

        def progress(n, s=scrypt):
            Stats.max_transport_buf = max(Stats.max_transport_buf, tbuf(s))
        run_error = await handle_streams_bounded(stream, scrypt.stdin, CHUNK,
                                                 progress, on_consumed)
        if spawn:
            nxt = spawn[0]
        scrypt.stdin.close()
        await scrypt.wait()
        assert scrypt.returncode == 0, (await scrypt.stderr.read())
        await queue.put(os.path.relpath(chunkfile, tmpdir))
    if nxt is not None:
        spare = await nxt
        spare.kill()
        await spare.wait()
        spare_file = basename + ".%03d.enc" % i
        if os.path.exists(spare_file):
            os.remove(spare_file)


async def main():
    mode, filt, img, tmpdir = sys.argv[1:5]
    os.makedirs(tmpdir, exist_ok=True)
    src = os.environ["CORE_ADMIN_SRC"]
    cmd = ["python3", "-m", "qubes.tarwriter",
           "--use-compress-program=%s" % filt, "--override-name=vm1/private.img", img]
    t0 = time.monotonic()
    if os.environ.get("PRODUCER"):
        # shell pipeline producing the (uncompressed) stream; compressed with
        # FILTER like tarwriter --use-compress-program does
        tar = await asyncio.create_subprocess_shell(
            os.environ["PRODUCER"] + " | " + filt, stdout=subprocess.PIPE)
    else:
        tar = await asyncio.create_subprocess_exec(
            *cmd, stdout=subprocess.PIPE, env=dict(os.environ, PYTHONPATH=src))
    queue = asyncio.Queue(10)
    sender = asyncio.ensure_future(send_worker(queue, tmpdir))
    basename = os.path.join(tmpdir, "vm1", "private.img")
    os.makedirs(os.path.dirname(basename), exist_ok=True)
    global DRAIN, HIGH_WATER
    DRAIN = mode.startswith("prespawn-drain")
    if mode == "prespawn-drain16":
        HIGH_WATER = 16 * 2**20
    if mode == "prespawn-bounded":
        HIGH_WATER = 16 * 2**20
    fn = {"upstream": split_and_send_upstream,
          "prespawn-bounded": split_and_send_bounded}.get(
              mode, split_and_send_prespawn)
    import threading
    stop = threading.Event()
    th = threading.Thread(target=rss_sampler, args=(stop,), daemon=True)
    th.start()
    await fn(tar.stdout, basename, queue, tmpdir)
    await tar.wait()
    await queue.put(None)
    await sender
    t1 = time.monotonic()
    stop.set()
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    me = resource.getrusage(resource.RUSAGE_SELF)
    print(f"mode={mode:9s} filter={filt:10s} img={os.path.basename(img):9s} "
          f"wall={t1-t0:6.1f}s children_cpu={ru.ru_utime+ru.ru_stime:6.1f}s "
          f"qubesd_like_cpu={me.ru_utime+me.ru_stime:5.2f}s "
          f"qubesd_like_maxrss={me.ru_maxrss/1024:6.0f}MiB "
          f"max_unflushed_buf={Stats.max_transport_buf/2**20:6.1f}MiB "
          f"max_sum_scrypt_rss={MAX_SCRYPT_RSS[0]/2**20:5.2f}GiB",
          flush=True)


asyncio.run(main())
