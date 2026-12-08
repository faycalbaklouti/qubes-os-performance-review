#!/usr/bin/python3
# Adds the side-channel rationale to the slicing-by-4 comment in qrexec-lib/crc32.c (comment only).
import sys
p = sys.argv[1]
s = open(p).read()
old = """    /* Four bytes per step ("slicing-by-4"), with byte-wise loads so that the
     * result does not depend on endianness or alignment.  As in the byte
     * loop, every table index is a byte of the CRC register XORed with a data
     * byte.  The byte loop below handles the rest, and the whole buffer if
     * 'inCrc32' does not fit in 32 bits (no caller passes such a value), so
     * the result is exactly what the plain byte loop gives for every input. */
"""
new = """    /* Four bytes per step ("slicing-by-4"), with byte-wise loads so that the
     * result does not depend on endianness or alignment.  As in the byte
     * loop, every table index is a byte of the CRC register XORed with a data
     * byte, so which table entries are used does not follow the data alone.
     * Do not slice wider: 8 or 16 bytes per step would index some tables with
     * plain data bytes, and the cache lines used would then show what kind of
     * data is being copied.  The byte loop below handles the rest, and the
     * whole buffer if 'inCrc32' does not fit in 32 bits (no caller passes such
     * a value), so the result is exactly what the plain byte loop gives for
     * every input. */
"""
assert s.count(old) == 1
s = s.replace(old, new)
open(p, "w").write(s)
