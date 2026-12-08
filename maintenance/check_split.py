#!/usr/bin/python3
"""Functional check of Backup._split_and_send (upstream vs. patched tree):
same chunk names, same chunk contents, no stray files, using a fake scrypt
(`sleep 0.3; cat > out`) to emulate key derivation followed by streaming.
Usage: check_split.py TREE
"""
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import unittest.mock

sys.path.insert(0, sys.argv[1])
import qubes.backup  # noqa: E402

CHUNK = 3 * 1024 * 1024
launched = []


async def fake_launch_scrypt(action, input_name, output_name, passphrase):
    assert action == "enc" and input_name == "-"
    launched.append(os.path.basename(output_name))
    return await asyncio.create_subprocess_exec(
        "sh", "-c", 'sleep 0.3; exec cat > "$0"', output_name,
        stdin=subprocess.PIPE, stderr=subprocess.PIPE)


async def run(size):
    tmpdir = tempfile.mkdtemp(prefix="pbm-split-", dir="/dev/shm")
    try:
        backup = qubes.backup.Backup(unittest.mock.Mock(), [],
                                     passphrase=b"test")
        backup.tmpdir = tmpdir
        backup.chunk_size = CHUNK
        data = os.urandom(size)
        reader = asyncio.StreamReader()
        reader.feed_data(data)
        reader.feed_eof()
        queue = asyncio.Queue()
        base = os.path.join(tmpdir, "vm1", "private.img")
        os.makedirs(os.path.dirname(base))
        launched.clear()
        await backup._split_and_send(reader, base, queue)
        names = []
        while not queue.empty():
            names.append(queue.get_nowait())
        content = b"".join(open(os.path.join(tmpdir, n), "rb").read()
                           for n in names)
        files = sorted(os.listdir(os.path.join(tmpdir, "vm1")))
        return names, content == data, files, list(launched)
    finally:
        shutil.rmtree(tmpdir)


def main():
    if hasattr(qubes.backup, "SCRYPT_STDIN_BUFFER"):
        qubes.backup.SCRYPT_STDIN_BUFFER = 256 * 1024  # exercise pre-start
    with unittest.mock.patch("qubes.backup.launch_scrypt",
                             fake_launch_scrypt):
        for size in (0, 1, CHUNK - 1, CHUNK, CHUNK + 1, 3 * CHUNK,
                     3 * CHUNK + 5):
            names, ok, files, started = asyncio.run(run(size))
            stray = sorted(set(files) - {os.path.basename(n) for n in names})
            print(f"size={size:9d} chunks={[os.path.basename(n) for n in names]}"
                  f" content_ok={ok} stray_files={stray}"
                  f" scrypt_started={len(started)}")


main()
