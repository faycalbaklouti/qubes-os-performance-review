#!/usr/bin/env python3
"""Fable verifier: MODEL of what the data-only tables of slicing-by-8 expose at a coarse
granularity (no attack, no measurement). Observable per 64 KiB chunk (one Crc32_ComputeBuf call
of the patched copy_file): for each of the 4 data-only tables, which of its 16 cache lines were
touched = which high nibbles occur among the bytes at offsets 4,5,6,7 mod 8.
For the byte loop and slicing-by-4 the same observable is 'every line touched' for every chunk
(see fp.log), so only the number of chunks (file length) is visible there."""
import os, sys, collections, hashlib
import numpy as np
CH = 65536
def masks(path):
    out = []
    with open(path, 'rb') as f:
        while True:
            b = f.read(CH)
            if len(b) < 4096: break
            a = np.frombuffer(b[:len(b) & ~7], dtype=np.uint8).reshape(-1, 8)
            m = 0
            for ph in (4, 5, 6, 7):
                m = (m << 16) | int(np.bitwise_or.reduce(np.left_shift(1, (a[:, ph] >> 4).astype(np.uint32))))
            out.append(m)
    return tuple(out)
files = []
for root in sys.argv[1:]:
    for dp, dn, fn in os.walk(root):
        for n in fn:
            p = os.path.join(dp, n)
            try:
                if os.path.islink(p) or not os.path.isfile(p): continue
                s = os.path.getsize(p)
                if 65536 <= s <= 8 << 20: files.append(p)
            except OSError: pass
files.sort(); files = files[:6000]
seen_content = set(); by_len = collections.Counter(); by_mask = collections.Counter(); rows = []
allfull = 0; nchunks = 0; fullchunks = 0
for p in files:
    try:
        h = hashlib.sha256(open(p, 'rb').read()).digest()
    except OSError: continue
    if h in seen_content: continue
    seen_content.add(h)
    m = masks(p)
    nchunks += len(m); fullchunks += sum(1 for x in m if x == (1 << 64) - 1)
    if all(x == (1 << 64) - 1 for x in m): allfull += 1
    by_len[len(m)] += 1; by_mask[m] += 1; rows.append((p, m))
n = len(rows)
print(f"distinct files (64 KiB..8 MiB): {n}; 64 KiB chunks: {nchunks}; chunks touching all 64 lines: {fullchunks} ({100*fullchunks/nchunks:.1f}%)")
print(f"files whose every chunk touches all 64 lines (nothing but the length visible): {allfull} ({100*allfull/n:.1f}%)")
print(f"files identified uniquely by chunk count alone (byte loop / slicing-by-4 observable): {sum(1 for p,m in rows if by_len[len(m)]==1)} ({100*sum(1 for p,m in rows if by_len[len(m)]==1)/n:.1f}%)")
print(f"files identified uniquely by the slicing-by-8 line-set sequence: {sum(1 for p,m in rows if by_mask[m]==1)} ({100*sum(1 for p,m in rows if by_mask[m]==1)/n:.1f}%)")
ext = collections.defaultdict(lambda: [0, 0])
for p, m in rows:
    e = os.path.splitext(p)[1].lower() or '(none)'
    if '.so' in os.path.basename(p): e = '.so*'
    ext[e][0] += 1; ext[e][1] += by_mask[m] == 1
for e, (c, u) in sorted(ext.items(), key=lambda kv: -kv[1][0])[:12]:
    print(f"  {e:10s} files {c:5d}  unique by line-set sequence {u:5d}")
