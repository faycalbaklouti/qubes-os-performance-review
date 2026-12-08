#!/usr/bin/python3
"""Error paths of Backup._split_and_send (upstream vs patched tree):
 A) scrypt dies mid-chunk (after reading 1 MiB) -> must raise, nothing queued
 B) task cancelled mid-stream -> no fake-scrypt process left, pre-started
    output not queued
Usage: t_split_err.py TREE"""
import asyncio, os, shutil, subprocess, sys, tempfile, unittest.mock, time
sys.path.insert(0, sys.argv[1])
import qubes.backup, qubes.exc
CHUNK = 3 * 1024 * 1024
TAG = "pbvmaint%d" % os.getpid()
mode = {"m": None}
n_started = [0]

async def fake_launch_scrypt(action, input_name, output_name, passphrase):
    n_started[0] += 1
    if mode["m"] == "die" and n_started[0] == 2:
        script = 'head -c 1048576 > "$0"; exit 1'
    else:
        script = 'sleep 0.3; exec cat > "$0"'
    return await asyncio.create_subprocess_exec(
        "sh", "-c", script + " # " + TAG, output_name,
        stdin=subprocess.PIPE, stderr=subprocess.PIPE)

async def run(m, size, slow=False):
    mode["m"] = m; n_started[0] = 0
    tmpdir = tempfile.mkdtemp(prefix="pbv-split-", dir="/dev/shm")
    try:
        backup = qubes.backup.Backup(unittest.mock.Mock(), [], passphrase=b"t")
        backup.tmpdir = tmpdir; backup.chunk_size = CHUNK
        reader = asyncio.StreamReader(limit=2**26)
        queue = asyncio.Queue()
        base = os.path.join(tmpdir, "vm1", "private.img")
        os.makedirs(os.path.dirname(base))
        data = os.urandom(size)
        async def feed():
            for off in range(0, size, 65536):
                reader.feed_data(data[off:off + 65536])
                if slow:
                    await asyncio.sleep(0.01)
            reader.feed_eof()
        feeder = asyncio.ensure_future(feed())
        task = asyncio.ensure_future(backup._split_and_send(reader, base, queue))
        res = None
        if m == "cancel":
            await asyncio.sleep(0.9)
            task.cancel()
        try:
            await task
            res = "returned normally"
        except asyncio.CancelledError:
            res = "CancelledError"
        except qubes.exc.QubesException as e:
            res = "QubesException: " + str(e)[:60]
        feeder.cancel()
        await asyncio.sleep(0.5)
        names = []
        while not queue.empty():
            names.append(os.path.basename(queue.get_nowait()))
        left = subprocess.run(["pgrep", "-fc", TAG], capture_output=True, text=True).stdout.strip()
        files = sorted(os.listdir(os.path.join(tmpdir, "vm1")))
        print(f"{m:7s} -> {res}; queued={names}; files_left={files}; started={n_started[0]}; procs_left={left}")
    finally:
        shutil.rmtree(tmpdir)

if hasattr(qubes.backup, "SCRYPT_STDIN_BUFFER"):
    qubes.backup.SCRYPT_STDIN_BUFFER = 256 * 1024
with unittest.mock.patch("qubes.backup.launch_scrypt", fake_launch_scrypt):
    asyncio.run(run("die", 3 * CHUNK + 5))
    asyncio.run(run("cancel", 6 * CHUNK, slow=True))
