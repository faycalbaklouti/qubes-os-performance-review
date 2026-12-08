#!/usr/bin/python3
"""Equivalence + microbenchmark: qubes.tarwriter.get_sparse_map upstream
(origin/main, loaded from git) vs perf/maintenance (working tree).

- 400 random layouts (sizes up to ~3.2 MB, odd sizes, data/zero runs around
  BUF_SIZE boundaries): sparse maps AND complete tar output (main(), with
  os.getpid fixed) must be byte-identical.
- one-core timing on 256 MiB sparse files (all zero; 32 data extents;
  64 MiB random data = no zero buffer at all).
Run from the qubes-core-admin work tree. Temporary files are removed.
"""
import hashlib
import importlib.util
import io
import os
import random
import subprocess
import sys
import tempfile
import time
from unittest import mock

sys.path.insert(0, os.getcwd())
import qubes.tarwriter as new  # noqa: E402

src = subprocess.check_output(["git", "show", "origin/main:qubes/tarwriter.py"])
spec = importlib.util.spec_from_loader("tarwriter_upstream", loader=None)
old = importlib.util.module_from_spec(spec)
exec(compile(src, "tarwriter_upstream.py", "exec"), old.__dict__)

B = new.BUF_SIZE
assert old.BUF_SIZE == B
workdir = tempfile.mkdtemp(dir=os.environ.get("WORKDIR"))


def tar_bytes(mod, path):
    out = os.path.join(workdir, "out.tar")
    with mock.patch("os.getpid", return_value=4242):
        mod.main(["--override-name", "vm/private.img", path, out])
    with open(out, "rb") as f:
        data = f.read()
    os.unlink(out)
    return data


rng = random.Random(20261208)
path = os.path.join(workdir, "img")
mismatch = 0
fast_cases = 0
for case in range(400):
    size = rng.choice([B, 2 * B, 3 * B, 4 * B, 8 * B]) + rng.choice(
        [0, 0, 1, 100, 511, 512, 513, 4096, -512, -1]
    )
    with open(path, "wb") as f:
        pos = 0
        while pos < size:
            run = rng.choice([1, 100, 512, 4096, B - 512, B, B + 512, 2 * B])
            if rng.random() < 0.35:
                f.seek(pos)
                f.write(os.urandom(min(run, size - pos)))
            pos += run
        f.truncate(size)
    with open(path, "rb") as f:
        m_old = list(old.get_sparse_map(f))
    with open(path, "rb") as f:
        m_new = list(new.get_sparse_map(f))
    with open(path, "rb") as f:
        zero_bufs = sum(
            1 for chunk in iter(lambda: f.read(B), b"")
            if len(chunk) == B and chunk == bytes(B)
        )
    fast_cases += zero_bufs > 0
    if m_old != m_new or tar_bytes(old, path) != tar_bytes(new, path):
        mismatch += 1
        print("MISMATCH", case, size, m_old[:4], m_new[:4])
print(f"random layouts: 400, with at least one all-zero buffer: {fast_cases}, "
      f"maps+tar output mismatches: {mismatch}")


def bench(label, mk):
    mk(path)
    res = {}
    for name, mod in (("upstream", old), ("patched", new)):
        best = None
        for _ in range(3):
            with open(path, "rb", buffering=0) as raw:
                f = io.BufferedReader(raw)
                t0 = time.process_time()
                m = list(mod.get_sparse_map(f))
                t = time.process_time() - t0
            best = t if best is None else min(best, t)
        res[name] = (best, hashlib.sha256(repr(m).encode()).hexdigest()[:12],
                     len(m))
    up, pa = res["upstream"], res["patched"]
    print(f"{label}: upstream {up[0]:.3f} s CPU, patched {pa[0]:.3f} s CPU "
          f"({up[0] / pa[0]:.1f}x); maps identical: {up[1:] == pa[1:]} "
          f"({up[2]} entries)")


def mk_zero(p):
    with open(p, "wb") as f:
        f.truncate(256 << 20)


def mk_extents(p):
    rng2 = random.Random(1)
    lib = open("/usr/lib/x86_64-linux-gnu/libc.so.6", "rb").read()
    with open(p, "wb") as f:
        for i in range(32):
            f.seek(i * (8 << 20) + rng2.randrange(0, 4 << 20) // 512 * 512)
            f.write(lib[: rng2.randrange(64 << 10, 1 << 20)])
        f.truncate(256 << 20)


def mk_random(p):
    with open(p, "wb") as f:
        f.write(os.urandom(64 << 20))


bench("256 MiB all zero", mk_zero)
bench("256 MiB, 32 data extents", mk_extents)
bench("64 MiB random (no zero buffer)", mk_random)
os.unlink(path)
os.rmdir(workdir)
