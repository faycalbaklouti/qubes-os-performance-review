#!/usr/bin/python3
# Rewrites qrexec-lib/crc32.c (in place) with a slicing-by-8 Crc32_ComputeBuf().
# The first of the 8 tables is checked against the table already in the file, so the
# existing table lines stay byte-for-byte the same in the diff.
import re
import sys

SLICES = int(sys.argv[2]) if len(sys.argv) > 2 else 8

POLY = 0xEDB88320
OLD_LOOP = '    /* Eight bytes per step ("slicing-by-8"), with byte-wise loads so that the\n     * result does not depend on endianness or alignment.  The byte loop below\n     * handles the rest, and the whole buffer if \'inCrc32\' does not fit in 32\n     * bits (no caller passes such a value), so the result is exactly what the\n     * plain byte loop gives for every input. */\n    if (crc32 == (uint32_t)crc32) {\n        c = (uint32_t)crc32;\n        for (; bufLen >= 8; bufLen -= 8, byteBuf += 8) {\n            c = crcTable[7][(c ^ byteBuf[0]) & 0xFF] ^\n                crcTable[6][((c >> 8) ^ byteBuf[1]) & 0xFF] ^\n                crcTable[5][((c >> 16) ^ byteBuf[2]) & 0xFF] ^\n                crcTable[4][(c >> 24) ^ byteBuf[3]] ^\n                crcTable[3][byteBuf[4]] ^\n                crcTable[2][byteBuf[5]] ^\n                crcTable[1][byteBuf[6]] ^\n                crcTable[0][byteBuf[7]];\n        }\n'
NEW4 = '    /* Four bytes per step ("slicing-by-4"), with byte-wise loads so that the\n     * result does not depend on endianness or alignment.  As in the byte\n     * loop, every table index is a byte of the CRC register XORed with a data\n     * byte.  The byte loop below handles the rest, and the whole buffer if\n     * \'inCrc32\' does not fit in 32 bits (no caller passes such a value), so\n     * the result is exactly what the plain byte loop gives for every input. */\n    if (crc32 == (uint32_t)crc32) {\n        c = (uint32_t)crc32;\n        for (; bufLen >= 4; bufLen -= 4, byteBuf += 4) {\n            c = crcTable[3][(c ^ byteBuf[0]) & 0xFF] ^\n                crcTable[2][((c >> 8) ^ byteBuf[1]) & 0xFF] ^\n                crcTable[1][((c >> 16) ^ byteBuf[2]) & 0xFF] ^\n                crcTable[0][(c >> 24) ^ byteBuf[3]];\n        }\n'
path = sys.argv[1]
src = open(path).read()

t0 = []
for n in range(256):
    c = n
    for _ in range(8):
        c = (c >> 1) ^ POLY if c & 1 else c >> 1
    t0.append(c)
tables = [t0]
for k in range(1, SLICES):
    prev = tables[-1]
    tables.append([(prev[n] >> 8) ^ t0[prev[n] & 0xFF] for n in range(256)])

start = src.index("    static const unsigned long crcTable[256] = {\n")
end = src.index("    return( crc32 ^ 0xFFFFFFFF );\n}\n", start)
old_table = src[start:src.index("};\n", start)]
old_values = [int(v, 16) for v in re.findall(r"0x[0-9A-Fa-f]{8}", old_table)]
assert old_values == t0, "generated table 0 differs from the existing table"


def fmt(table):
    lines = []
    for i in range(0, 256, 7):
        lines.append("   " + ",".join("0x%08X" % v for v in table[i:i + 7]))
    return ",\n".join(lines)


body = """    /* crcTable[0] is the classic byte-at-a-time table; crcTable[k][n] is the
     * CRC-32 register update for byte n followed by k zero bytes:
     * crcTable[k][n] = (crcTable[k-1][n] >> 8) ^ crcTable[0][crcTable[k-1][n] & 0xFF] */
    static const uint32_t crcTable[%d][256] = { {
""" % SLICES
body += " }, {\n".join(fmt(t) for t in tables)
body += """ } };
    unsigned long crc32;
    const unsigned char *byteBuf;
    uint32_t c;

    /** accumulate crc32 for buffer **/
    crc32 = inCrc32 ^ 0xFFFFFFFF;
    byteBuf = (const unsigned char*) buf;
    /* Eight bytes per step ("slicing-by-8"), with byte-wise loads so that the
     * result does not depend on endianness or alignment.  The byte loop below
     * handles the rest, and the whole buffer if 'inCrc32' does not fit in 32
     * bits (no caller passes such a value), so the result is exactly what the
     * plain byte loop gives for every input. */
    if (crc32 == (uint32_t)crc32) {
        c = (uint32_t)crc32;
        for (; bufLen >= 8; bufLen -= 8, byteBuf += 8) {
            c = crcTable[7][(c ^ byteBuf[0]) & 0xFF] ^
                crcTable[6][((c >> 8) ^ byteBuf[1]) & 0xFF] ^
                crcTable[5][((c >> 16) ^ byteBuf[2]) & 0xFF] ^
                crcTable[4][(c >> 24) ^ byteBuf[3]] ^
                crcTable[3][byteBuf[4]] ^
                crcTable[2][byteBuf[5]] ^
                crcTable[1][byteBuf[6]] ^
                crcTable[0][byteBuf[7]];
        }
        crc32 = c;
    }
    for (; bufLen > 0; bufLen--, byteBuf++) {
        crc32 = (crc32 >> 8) ^ crcTable[0][ (crc32 ^ *byteBuf) & 0xFF ];
    }
"""
src = src[:start] + body + src[end:]
src = src.replace("#include <stdio.h>\n#include <stdlib.h>\n",
                  "#include <stdint.h>\n#include <stdio.h>\n#include <stdlib.h>\n", 1)
assert "#include <stdint.h>" in src
if SLICES == 4:
    src = src.replace(OLD_LOOP, NEW4)
    assert NEW4 in src
open(path, "w").write(src)
