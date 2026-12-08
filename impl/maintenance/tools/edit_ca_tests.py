#!/usr/bin/python3
"""qubes-core-admin: tarwriter sparse map tests (run in the repo root)"""


def sub(path, old, new, count=1):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.count(old) == count, (path, old, text.count(old))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))


T = "qubes/tests/tarwriter.py"
sub(T, """import os
import subprocess
import sys
import tempfile

import shutil
""", """import os
import subprocess
import sys
import tempfile
from unittest import mock

import shutil
""")

sub(T, """    def write_sparse_chunks(self, num_chunks):
        with open(self.input_path, "w") as f:
            for i in range(num_chunks):
                f.seek(8192 * i)
                f.write("a" * 4096)
""", """    def write_sparse_chunks(self, num_chunks):
        with open(self.input_path, "w") as f:
            for i in range(num_chunks):
                f.seek(8192 * i)
                f.write("a" * 4096)

    def write_data_chunks(self, size, chunks):
        with open(self.input_path, "wb") as f:
            for offset, length in chunks:
                f.seek(offset)
                f.write(b"a" * length)
            f.truncate(size)

    def get_sparse_map(self):
        with open(self.input_path, "rb") as f:
            return list(qubes.tarwriter.get_sparse_map(f))
""")

sub(T, """        self.assertEqual(proc.returncode, 3)
""", """        self.assertEqual(proc.returncode, 3)

    def test_020_sparse_map_buffer_boundaries(self):
        buf = qubes.tarwriter.BUF_SIZE
        cases = [
            # file size, data chunks (offset, length), expected sparse map
            (3 * buf + 100, [], [(3 * buf + 100, 0)]),
            (
                3 * buf + 100,
                [(buf - 512, 1024)],
                [(buf - 512, 1024), (3 * buf + 100, 0)],
            ),
            (
                3 * buf,
                [(buf - 512, buf + 512)],
                [(buf - 512, buf + 512), (3 * buf, 0)],
            ),
            (
                2 * buf + 512,
                [(buf - 512, 512), (2 * buf + 511, 1)],
                [(buf - 512, 512), (2 * buf, 512)],
            ),
        ]
        for size, chunks, expected_map in cases:
            with self.subTest(size=size, chunks=chunks):
                self.write_data_chunks(size, chunks)
                self.assertEqual(self.get_sparse_map(), expected_map)
                qubes.tarwriter.main([self.input_path, self.output_path])
                shutil.rmtree(self.extract_dir)
                os.mkdir(self.extract_dir)
                self.assertTarExtractable()

    def test_021_sparse_map_odd_size(self):
        buf = qubes.tarwriter.BUF_SIZE
        cases = [
            # file size, data chunks (offset, length), expected sparse map
            (
                2 * buf + 1,
                [(buf - 512, 512), (2 * buf, 1)],
                [(buf - 512, 512), (2 * buf, 1)],
            ),
            (
                2 * buf + 1,
                [(buf - 512, 512)],
                [(buf - 512, 512), (2 * buf + 1, 0)],
            ),
            # the last, partial block is compared together with the rest of
            # the buffer left from the previous read, so this zero tail is
            # kept as data
            (buf + 100, [(0, 512)], [(0, 512), (buf, 100)]),
        ]
        for size, chunks, expected_map in cases:
            with self.subTest(size=size, chunks=chunks):
                self.write_data_chunks(size, chunks)
                self.assertEqual(self.get_sparse_map(), expected_map)

    def test_022_sparse_map_zero_buffers(self):
        # buffers that are all zero are not checked block by block
        buf = qubes.tarwriter.BUF_SIZE
        self.write_data_chunks(4 * buf, [(buf, 512)])
        checked_blocks = 0

        def counting_range(*args):
            nonlocal checked_blocks
            blocks = range(*args)
            checked_blocks += len(blocks)
            return blocks

        with mock.patch.object(
            qubes.tarwriter, "range", counting_range, create=True
        ):
            sparse_map = self.get_sparse_map()
        self.assertEqual(sparse_map, [(buf, 512), (4 * buf, 0)])
        self.assertEqual(checked_blocks, buf // 512)
""")
