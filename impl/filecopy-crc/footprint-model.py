#!/usr/bin/python3
"""Standalone model (not an attack): which cache lines of the CRC tables are touched while
hashing different kinds of data, per window of W bytes, for the current byte loop (table of
256 unsigned long = 8 bytes per entry, 8 entries per 64-byte line), slicing-by-4 and
slicing-by-8 (tables of 256 uint32_t, 16 entries per line). A coarse cache observer that
sees which lines were used during a window learns nothing about the data if the answer is
the same for every kind of data."""
import os
import random

POLY = 0xEDB88320
T = [[0] * 256 for _ in range(8)]
for n in range(256):
    c = n
    for _ in range(8):
        c = (c >> 1) ^ POLY if c & 1 else c >> 1
    T[0][n] = c
for k in range(1, 8):
    for n in range(256):
        T[k][n] = (T[k - 1][n] >> 8) ^ T[0][T[k - 1][n] & 0xFF]


def sarwate(data):
    c, out = 0xFFFFFFFF, []
    for b in data:
        i = (c ^ b) & 0xFF
        out.append([(0, i >> 3)])
        c = (c >> 8) ^ T[0][i]
    return out, 1


def slicing(data, n):
    c, out = 0xFFFFFFFF, []
    for off in range(0, len(data) - n + 1, n):
        p = data[off:off + n]
        idx = [((c >> (8 * j)) ^ p[j]) & 0xFF if j < 4 else p[j] for j in range(n)]
        out.append([(n - 1 - j, idx[j] >> 4) for j in range(n)])
        v = 0
        for j in range(n):
            v ^= T[n - 1 - j][idx[j]]
        c = v
    return out, n


def profile(steps, per_step, window):
    w = max(1, window // per_step)
    res = {}
    for start in range(0, len(steps) - w + 1, w):
        seen = {}
        for s in steps[start:start + w]:
            for tab, line in s:
                seen.setdefault(tab, set()).add(line)
        for tab, lines in seen.items():
            res.setdefault(tab, []).append(len(lines))
    return {tab: (min(v), max(v)) for tab, v in sorted(res.items())}


random.seed(1)
kinds = {
    "zeros": bytes(65536),
    "ascii text": bytes(random.choice(b"etaoin shrdlu ETAOIN.,\n0123456789") for _ in range(65536)),
    "random": os.urandom(65536),
}
for window in (256, 4096):
    print(f"window {window} bytes: distinct cache lines touched per table (min-max over windows)")
    for name, fn in (("byte loop (now)", sarwate), ("slicing-by-4", lambda d: slicing(d, 4)),
                     ("slicing-by-8", lambda d: slicing(d, 8))):
        for kind, data in kinds.items():
            steps, per = fn(data)
            prof = profile(steps, per, window)
            total = 32 if per == 1 else 16
            print(f"  {name:16} {kind:10} " + " ".join(
                f"T{t}:{a}-{b}/{total}" for t, (a, b) in prof.items()))
