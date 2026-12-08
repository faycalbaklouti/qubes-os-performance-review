/* Lab microbenchmark: CRC-32 of qrexec-lib (Sarwate, byte at a time, compiled from the
 * upstream crc32.c unchanged) against zlib crc32() and a slice-by-8 version.
 * Checks that all three give the same value, then measures throughput when fed in
 * 4096-byte chunks, as copy_file() does today. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <zlib.h>

unsigned long Crc32_ComputeBuf(unsigned long inCrc32, const void *buf, size_t bufLen);

static uint32_t t8[8][256];
static void s8_init(void) {
    for (uint32_t i = 0; i < 256; i++) {
        uint32_t c = i;
        for (int k = 0; k < 8; k++) c = (c & 1) ? (c >> 1) ^ 0xEDB88320u : c >> 1;
        t8[0][i] = c;
    }
    for (uint32_t i = 0; i < 256; i++)
        for (int s = 1; s < 8; s++)
            t8[s][i] = (t8[s-1][i] >> 8) ^ t8[0][t8[s-1][i] & 0xff];
}
static unsigned long s8_crc(unsigned long crc_in, const void *buf, size_t len) {
    const unsigned char *p = buf;
    uint32_t crc = (uint32_t)crc_in ^ 0xFFFFFFFFu;
    while (len && ((uintptr_t)p & 7)) { crc = t8[0][(crc ^ *p++) & 0xff] ^ (crc >> 8); len--; }
    while (len >= 8) {
        uint32_t a, b;
        memcpy(&a, p, 4); memcpy(&b, p + 4, 4);
        a ^= crc;
        crc = t8[7][a & 0xff] ^ t8[6][(a >> 8) & 0xff] ^ t8[5][(a >> 16) & 0xff] ^ t8[4][a >> 24] ^
              t8[3][b & 0xff] ^ t8[2][(b >> 8) & 0xff] ^ t8[1][(b >> 16) & 0xff] ^ t8[0][b >> 24];
        p += 8; len -= 8;
    }
    while (len--) crc = t8[0][(crc ^ *p++) & 0xff] ^ (crc >> 8);
    return crc ^ 0xFFFFFFFFu;
}
static unsigned long z_crc(unsigned long c, const void *b, size_t l) { return crc32(c, b, (uInt)l); }

static double now(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec / 1e9; }
static double cpu(void) { struct timespec ts; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &ts); return ts.tv_sec + ts.tv_nsec / 1e9; }

int main(int argc, char **argv) {
    size_t total_mib = argc > 1 ? strtoul(argv[1], NULL, 10) : 512;
    size_t bufsz = 16u << 20, chunk = 4096;
    unsigned char *buf = malloc(bufsz);
    if (!buf) return 1;
    srand(12345);
    for (size_t i = 0; i < bufsz; i++) buf[i] = (unsigned char)(rand() >> 7);
    s8_init();
    /* equivalence: random offsets/lengths, chained */
    unsigned long a = 0, b = 0, c = 0;
    for (int i = 0; i < 20000; i++) {
        size_t off = (size_t)rand() % (bufsz - 70000), len = (size_t)rand() % 70000;
        a = Crc32_ComputeBuf(a, buf + off, len); b = s8_crc(b, buf + off, len); c = z_crc(c, buf + off, len);
        if (a != b || a != c) { printf("MISMATCH at %d: %lx %lx %lx\n", i, a, b, c); return 2; }
    }
    printf("equivalence: 20000 random chained slices identical (final %08lx), zlib %s\n", a, zlibVersion());
    struct { const char *n; unsigned long (*f)(unsigned long, const void *, size_t); } impl[] = {
        {"qrexec-lib Crc32_ComputeBuf", Crc32_ComputeBuf}, {"slice-by-8", s8_crc}, {"zlib crc32", z_crc} };
    for (int k = 0; k < 3; k++) {
        size_t rounds = total_mib / (bufsz >> 20);
        unsigned long crc = 0; double t0 = now(), c0 = cpu();
        for (size_t r = 0; r < rounds; r++)
            for (size_t o = 0; o < bufsz; o += chunk) crc = impl[k].f(crc, buf + o, chunk);
        double dt = now() - t0, dc = cpu() - c0;
        printf("%-28s %6zu MiB in 4 KiB chunks: %7.0f MB/s, %.3f CPU s per GiB (crc %08lx)\n",
               impl[k].n, rounds * (bufsz >> 20), rounds * bufsz / dt / 1e6, dc / (rounds * bufsz) * (1 << 30), crc);
    }
    return 0;
}
