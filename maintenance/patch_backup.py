#!/usr/bin/python3
"""Prototype for qubes/backup.py (run inside a qubes-core-admin tree):

* handle_streams(): await drain() so qubesd buffers at most
  SCRYPT_STDIN_BUFFER per scrypt process instead of up to a whole chunk;
* _split_and_send(): once the current chunk's scrypt provably reads its input
  (its key derivation is done), start the next chunk's scrypt, so that its key
  derivation overlaps the streaming of the current chunk (still one key
  derivation at a time); an unused pre-started process is killed and its
  output removed, it is never queued;
* SendWorker queue: 10 -> 2 encrypted chunks waiting in tmpdir (/tmp, tmpfs).

Chunk boundaries, file names, passphrase strings, scrypt invocation and
parameters are unchanged.
"""

PATH = "qubes/backup.py"


def sub(text, old, new, count=1):
    assert text.count(old) == count, (old, text.count(old))
    return text.replace(old, new)


with open(PATH) as f:
    t = f.read()

t = sub(t, '''import asyncio
import datetime
''', '''import asyncio
import contextlib
import datetime
''')

t = sub(t, '''BLKSIZE = 512
''', '''BLKSIZE = 512

#: most data qubesd buffers for one scrypt process (enough to keep the
#: compressor running for a while when scrypt is not reading)
SCRYPT_STDIN_BUFFER = 16 * 1024 * 1024
#: encrypted chunks (up to chunk_size each, in tmpdir) waiting to be sent
SEND_QUEUE_LENGTH = 2
''')

# _split_and_send
old_split = t[t.index("    async def _split_and_send("):
              t.index("    async def _wrap_and_send_files(")]
new_split = '''    async def _launch_chunk_scrypt(self, chunkfile):
        """Start scrypt encrypting (and integrity protecting) one chunk."""
        scrypt_passphrase = (
            "{backup_id}!{filename}!".format(
                backup_id=self.backup_id,
                filename=os.path.relpath(chunkfile[:-4], self.tmpdir),
            ).encode()
            + self.passphrase
        )
        scrypt = await launch_scrypt("enc", "-", chunkfile, scrypt_passphrase)
        transport = getattr(scrypt.stdin, "transport", None)
        if transport is not None:
            transport.set_write_buffer_limits(high=SCRYPT_STDIN_BUFFER)
        return scrypt

    @staticmethod
    async def _discard_scrypt(scrypt_future, chunkfile):
        """Stop a scrypt started in advance for a chunk that is not needed,
        and remove its output - it is never sent."""
        try:
            scrypt = await scrypt_future
        except Exception:  # pylint: disable=broad-except
            scrypt = None
        if scrypt is not None and scrypt.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                scrypt.kill()
            await scrypt.wait()
        with contextlib.suppress(FileNotFoundError):
            os.unlink(chunkfile)

    async def _split_and_send(self, input_stream, file_basename, output_queue):
        """Split *input_stream* into parts of max *chunk_size* bytes and send
        to *output_queue*.

        :param input_stream: stream (asyncio reader stream) of data to split
        :param file_basename: basename (i.e. without part number and '.enc')
        of output files
        :param output_queue: asyncio.Queue instance to put produced files to
        - queue will get only filenames of written chunks
        """
        # Wait for compressor (tar) process to finish or for any
        # error of other subprocesses
        i = 0
        run_error = "size_limit"
        scrypt = None
        next_scrypt = None
        try:
            while run_error == "size_limit":
                # Prepare a first chunk
                chunkfile = file_basename + ".%03d.enc" % i
                i += 1

                # Start encrypt, scrypt will also handle integrity
                # protection
                if next_scrypt is not None:
                    scrypt_future, next_scrypt = next_scrypt, None
                    scrypt = await scrypt_future
                else:
                    scrypt = await self._launch_chunk_scrypt(chunkfile)

                def start_next(name=file_basename + ".%03d.enc" % i):
                    # this chunk's scrypt reads its input, so it is done
                    # deriving its key: derive the next chunk's key while
                    # this one is streamed (one key derivation at a time)
                    nonlocal next_scrypt
                    next_scrypt = asyncio.ensure_future(
                        self._launch_chunk_scrypt(name)
                    )

                try:
                    run_error = await handle_streams(
                        input_stream,
                        scrypt.stdin,
                        self.chunk_size,
                        self._add_vm_progress,
                        start_next,
                    )
                    self.log.debug(
                        "handle_streams returned: {}".format(run_error)
                    )
                except:
                    scrypt.terminate()
                    raise

                scrypt.stdin.close()
                await scrypt.wait()
                self.log.debug(
                    "scrypt return code: {}".format(scrypt.returncode)
                )
                if scrypt.returncode:
                    raise qubes.exc.QubesException(
                        "Failed to encrypt backup file {}: {}".format(
                            os.path.relpath(chunkfile, self.tmpdir),
                            (await scrypt.stderr.read()).decode(
                                errors="replace"
                            ),
                        )
                    )

                # Send the chunk to the backup target
                await output_queue.put(os.path.relpath(chunkfile, self.tmpdir))
        finally:
            if next_scrypt is not None:
                await self._discard_scrypt(
                    next_scrypt, file_basename + ".%03d.enc" % i
                )

'''
t = t.replace(old_split, new_split)

t = sub(t, '''        to_send = asyncio.Queue(10)''',
        '''        to_send = asyncio.Queue(SEND_QUEUE_LENGTH)''')

old_hs = t[t.index("async def handle_streams("):t.index("# vim:sw=4:et:")]
new_hs = '''async def handle_streams(
    stream_in,
    stream_out,
    size_limit=None,
    progress_callback=None,
    consumed_callback=None,
):
    """
    Copy stream_in to all streams_out and monitor all mentioned processes.
    If any of them terminate with non-zero code, interrupt the process. Copy
    at most `size_limit` data (if given).

    :param stream_in: StreamReader object to read data from
    :param stream_out: StreamWriter object to write data to
    :param size_limit: int maximum data amount to process
    :param progress_callback: callable function to report progress, will be
        given copied data size (it should accumulate internally)
    :param consumed_callback: called (once) as soon as the reader is known to
        have consumed some data
    :return: "size_limit" or None (no error)
    """
    buffer_size = 409600
    bytes_copied = 0
    # more than the write buffer limit, the pipe capacity and one buffer
    # written, and drain() returned: the reader has consumed data
    transport = getattr(stream_out, "transport", None)
    high_water = (
        transport.get_write_buffer_limits()[1]
        if transport is not None
        else 0
    )
    consumed_threshold = high_water + 1024 * 1024 + buffer_size
    while True:
        if size_limit:
            to_copy = min(buffer_size, size_limit - bytes_copied)
            if to_copy <= 0:
                return "size_limit"
        else:
            to_copy = buffer_size
        buf = await stream_in.read(to_copy)
        if not buf:
            # done
            break

        if callable(progress_callback):
            progress_callback(len(buf))
        stream_out.write(buf)
        try:
            await stream_out.drain()
        except (ConnectionResetError, BrokenPipeError):
            # the reader is gone; the caller reports its exit status
            return None
        bytes_copied += len(buf)
        if consumed_callback is not None and bytes_copied > consumed_threshold:
            consumed_callback()
            consumed_callback = None
    return None


'''
t = t.replace(old_hs, new_hs)

with open(PATH, "w") as f:
    f.write(t)
print("patched", PATH)
