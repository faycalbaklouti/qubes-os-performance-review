#!/usr/bin/python3
"""Microbenchmark: qubes.tarwriter.get_sparse_map (upstream) vs. faster
variants that must return a bit-identical sparse map.

Usage: bench_sparse.py FILE [FILE...]
"""
import sys
import os
import time
import resource
import tarfile

sys.path.insert(0, os.environ.get("CORE_ADMIN_SRC", "."))
import qubes.tarwriter as tw  # upstream code under test

BUF_SIZE = tw.BUF_SIZE
BLK = tarfile.BLOCKSIZE
ZERO_BUF = bytes(BUF_SIZE)


def sparse_map_fastzero(input_file):
    """Same algorithm as upstream, plus a fast path: if the whole buffer is
    zero (one C-level memcmp), handle it as a single hole instead of
    BUF_SIZE/512 Python iterations."""
    zero_block = bytearray(BLK)
    buf = bytearray(BUF_SIZE)
    in_data_block = False
    data_block_start = 0
    buf_start_offset = 0
    while True:
        buf_len = input_file.readinto(buf)
        if not buf_len:
            break
        if buf_len == BUF_SIZE and buf == ZERO_BUF:
            if in_data_block:
                in_data_block = False
                yield (data_block_start, buf_start_offset - data_block_start)
            buf_start_offset += buf_len
            continue
        for offset in range(0, buf_len, BLK):
            if buf[offset : offset + BLK] == zero_block:
                if in_data_block:
                    in_data_block = False
                    yield (
                        data_block_start,
                        buf_start_offset + offset - data_block_start,
                    )
            else:
                if not in_data_block:
                    in_data_block = True
                    data_block_start = buf_start_offset + offset
        buf_start_offset += buf_len
    if in_data_block:
        yield (data_block_start, buf_start_offset - data_block_start)
    else:
        yield (buf_start_offset, 0)


ZERO_BLK_BYTES = bytes(BLK)


def sparse_map_find(input_file):
    """Fast path for all-zero buffers plus, for mixed buffers, use the C-level
    bytes.find() to jump to candidate zero blocks instead of testing every
    512-byte block in Python. Identical output to upstream: a block is a hole
    iff all its 512 bytes are zero; a trailing partial block (only possible at
    EOF) is compared against a zero block of the same length, exactly like
    upstream's slice comparison (which compares unequal lengths as unequal,
    i.e. a short trailing block is always data)."""
    buf = bytearray(BUF_SIZE)
    mv = memoryview(buf)
    in_data_block = False
    data_block_start = 0
    buf_start_offset = 0
    while True:
        buf_len = input_file.readinto(buf)
        if not buf_len:
            break
        if buf_len == BUF_SIZE and buf == ZERO_BUF:
            if in_data_block:
                in_data_block = False
                yield (data_block_start, buf_start_offset - data_block_start)
            buf_start_offset += buf_len
            continue
        # number of full blocks; upstream treats a short trailing block as
        # data (bytearray of len < 512 never equals the 512-byte zero block)
        full_end = buf_len - (buf_len % BLK)
        offset = 0
        while offset < buf_len:
            # find the next aligned all-zero block at or after offset
            zpos = -1
            search = offset
            while search < full_end:
                pos = buf.find(ZERO_BLK_BYTES, search, full_end)
                if pos < 0:
                    break
                aligned = -(-pos // BLK) * BLK
                if aligned + BLK <= full_end and \
                        mv[aligned:aligned + BLK] == ZERO_BLK_BYTES:
                    zpos = aligned
                    break
                # a zero run of >=512 bytes starting at pos but not covering
                # an aligned block; continue after it
                search = pos + 1 if aligned == pos else aligned
            data_end = zpos if zpos >= 0 else buf_len
            if data_end > offset:
                # [offset, data_end) is data
                if not in_data_block:
                    in_data_block = True
                    data_block_start = buf_start_offset + offset
                offset = data_end
            if zpos < 0:
                break
            # zero block(s) starting at zpos: extend over consecutive zero
            # blocks
            if in_data_block:
                in_data_block = False
                yield (data_block_start,
                       buf_start_offset + zpos - data_block_start)
            offset = zpos + BLK
            while offset + BLK <= full_end and \
                    mv[offset:offset + BLK] == ZERO_BLK_BYTES:
                offset += BLK
        buf_start_offset += buf_len
    if in_data_block:
        yield (data_block_start, buf_start_offset - data_block_start)
    else:
        yield (buf_start_offset, 0)


VARIANTS = [
    ("upstream", tw.get_sparse_map),
    ("fastzero", sparse_map_fastzero),
    ("fastzero+find", sparse_map_find),
]


def cpu():
    r = resource.getrusage(resource.RUSAGE_SELF)
    return r.ru_utime + r.ru_stime


def main():
    for path in sys.argv[1:]:
        size = os.path.getsize(path)
        ref = None
        for name, fn in VARIANTS:
            with open(path, "rb") as f:
                t0, c0 = time.monotonic(), cpu()
                res = list(fn(f))
                t1, c1 = time.monotonic(), cpu()
            if ref is None:
                ref = res
                same = "ref"
            else:
                same = "IDENTICAL" if res == ref else "DIFFERENT!"
            print(f"{os.path.basename(path)} size={size/2**30:.3f}GiB "
                  f"{name:14s} wall={t1-t0:7.2f}s cpu={c1-c0:7.2f}s "
                  f"cpu/GiB={(c1-c0)/(size/2**30):6.2f}s "
                  f"extents={len(res)} {same}", flush=True)


if __name__ == "__main__":
    main()
