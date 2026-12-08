#!/usr/bin/python3
"""qubes-core-admin: tarwriter all-zero buffer fast path (run in the repo root)"""


def sub(path, old, new, count=1):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.count(old) == count, (path, old, text.count(old))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))


sub("qubes/tarwriter.py", """    zero_block = bytearray(tarfile.BLOCKSIZE)
    buf = bytearray(BUF_SIZE)
    in_data_block = False
    data_block_start = 0
    buf_start_offset = 0
    while True:
        buf_len = input_file.readinto(buf)
        if not buf_len:
            break
        for offset in range(0, buf_len, tarfile.BLOCKSIZE):
""", """    zero_block = bytearray(tarfile.BLOCKSIZE)
    zero_buf = bytes(BUF_SIZE)
    buf = bytearray(BUF_SIZE)
    in_data_block = False
    data_block_start = 0
    buf_start_offset = 0
    while True:
        buf_len = input_file.readinto(buf)
        if not buf_len:
            break
        if buf_len == BUF_SIZE and buf == zero_buf:
            # a whole zero buffer, common in volumes: one comparison instead
            # of one per block
            if in_data_block:
                in_data_block = False
                yield (data_block_start, buf_start_offset - data_block_start)
            buf_start_offset += buf_len
            continue
        for offset in range(0, buf_len, tarfile.BLOCKSIZE):
""")
