/* CRC-only microbenchmark of design alternatives (not part of the patch):
 *  sarwate  - the current byte-at-a-time loop
 *  s4-bytes - slicing-by-4 with byte-wise indexing (every index is CRC state ^ data)
 *  s8-bytes - slicing-by-8 with byte-wise indexing (the patch)
 *  s8-words - slicing-by-8 with little-endian 32-bit loads via memcpy (needs an endian #if)
 *  s16-bytes- slicing-by-16 with byte-wise indexing (16 KiB of tables)
 *  zlib     - crc32_z() of the system zlib (zlib 1.3 on Ubuntu, zlib-ng-compat on Fedora)
 * usage: crcvariants MIB    (data fed in 64 KiB pieces from a 1 MiB random buffer) */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <zlib.h>

static uint32_t T[16][256];

static void init(void)
{
    for (unsigned n = 0; n < 256; n++) {
        uint32_t c = n;
        for (int k = 0; k < 8; k++)
            c = (c >> 1) ^ (0xEDB88320 & (0u - (c & 1)));
        T[0][n] = c;
    }
    for (int k = 1; k < 16; k++)
        for (unsigned n = 0; n < 256; n++)
            T[k][n] = (T[k - 1][n] >> 8) ^ T[0][T[k - 1][n] & 0xFF];
}

__attribute__((noinline)) static uint32_t sarwate(uint32_t crc, const unsigned char *p, size_t len)
{
    crc ^= 0xFFFFFFFF;
    while (len--)
        crc = (crc >> 8) ^ T[0][(crc ^ *p++) & 0xFF];
    return crc ^ 0xFFFFFFFF;
}

__attribute__((noinline)) static uint32_t s4_bytes(uint32_t c, const unsigned char *p, size_t len)
{
    c ^= 0xFFFFFFFF;
    for (; len >= 4; len -= 4, p += 4)
        c = T[3][(c ^ p[0]) & 0xFF] ^ T[2][((c >> 8) ^ p[1]) & 0xFF] ^
            T[1][((c >> 16) ^ p[2]) & 0xFF] ^ T[0][(c >> 24) ^ p[3]];
    while (len--)
        c = (c >> 8) ^ T[0][(c ^ *p++) & 0xFF];
    return c ^ 0xFFFFFFFF;
}

__attribute__((noinline)) static uint32_t s8_bytes(uint32_t c, const unsigned char *p, size_t len)
{
    c ^= 0xFFFFFFFF;
    for (; len >= 8; len -= 8, p += 8)
        c = T[7][(c ^ p[0]) & 0xFF] ^ T[6][((c >> 8) ^ p[1]) & 0xFF] ^
            T[5][((c >> 16) ^ p[2]) & 0xFF] ^ T[4][(c >> 24) ^ p[3]] ^
            T[3][p[4]] ^ T[2][p[5]] ^ T[1][p[6]] ^ T[0][p[7]];
    while (len--)
        c = (c >> 8) ^ T[0][(c ^ *p++) & 0xFF];
    return c ^ 0xFFFFFFFF;
}

__attribute__((noinline)) static uint32_t s8_words(uint32_t c, const unsigned char *p, size_t len)
{
    uint32_t a, b;
    c ^= 0xFFFFFFFF;
    for (; len >= 8; len -= 8, p += 8) {
        memcpy(&a, p, 4);
        memcpy(&b, p + 4, 4);
        a ^= c;
        c = T[7][a & 0xFF] ^ T[6][(a >> 8) & 0xFF] ^ T[5][(a >> 16) & 0xFF] ^ T[4][a >> 24] ^
            T[3][b & 0xFF] ^ T[2][(b >> 8) & 0xFF] ^ T[1][(b >> 16) & 0xFF] ^ T[0][b >> 24];
    }
    while (len--)
        c = (c >> 8) ^ T[0][(c ^ *p++) & 0xFF];
    return c ^ 0xFFFFFFFF;
}

__attribute__((noinline)) static uint32_t s16_bytes(uint32_t c, const unsigned char *p, size_t len)
{
    c ^= 0xFFFFFFFF;
    for (; len >= 16; len -= 16, p += 16)
        c = T[15][(c ^ p[0]) & 0xFF] ^ T[14][((c >> 8) ^ p[1]) & 0xFF] ^
            T[13][((c >> 16) ^ p[2]) & 0xFF] ^ T[12][(c >> 24) ^ p[3]] ^
            T[11][p[4]] ^ T[10][p[5]] ^ T[9][p[6]] ^ T[8][p[7]] ^
            T[7][p[8]] ^ T[6][p[9]] ^ T[5][p[10]] ^ T[4][p[11]] ^
            T[3][p[12]] ^ T[2][p[13]] ^ T[1][p[14]] ^ T[0][p[15]];
    while (len--)
        c = (c >> 8) ^ T[0][(c ^ *p++) & 0xFF];
    return c ^ 0xFFFFFFFF;
}

__attribute__((noinline)) static uint32_t zlib_crc(uint32_t c, const unsigned char *p, size_t len)
{
    return (uint32_t)crc32_z(c, p, len);
}

int main(int argc, char **argv)
{
    static const struct { const char *name; uint32_t (*f)(uint32_t, const unsigned char *, size_t); } v[] = {
        { "sarwate", sarwate }, { "s4-bytes", s4_bytes }, { "s8-bytes", s8_bytes }, { "s8-words", s8_words }, { "s16-bytes", s16_bytes }, { "zlib", zlib_crc },
    };
#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
    fprintf(stderr, "s8-words assumes little endian\n");
    return 2;
#endif
    long mib = argc > 1 ? atol(argv[1]) : 256;
    static unsigned char buf[1 << 20];
    uint64_t s = 88172645463325252ULL;
    init();
    for (size_t i = 0; i < sizeof buf; i++) {
        s ^= s << 13; s ^= s >> 7; s ^= s << 17;
        buf[i] = (unsigned char)s;
    }
    uint32_t ref = 0;
    printf("zlib %s\n", zlibVersion());
    for (int round = 0; round < 2; round++) {
        for (size_t k = 0; k < sizeof v / sizeof v[0]; k++) {
            long reps = k ? mib : (mib + 3) / 4;    /* the slow loop gets a quarter of the data */
            uint32_t c = 0;
            struct timespec a, b;
            clock_gettime(CLOCK_THREAD_CPUTIME_ID, &a);
            for (long r = 0; r < reps; r++)
                for (size_t off = 0; off < sizeof buf; off += 65536)
                    c = v[k].f(c, buf + off, 65536);
            clock_gettime(CLOCK_THREAD_CPUTIME_ID, &b);
            double t = b.tv_sec - a.tv_sec + (b.tv_nsec - a.tv_nsec) / 1e9;
            uint32_t one = v[k].f(0, buf, sizeof buf);
            if (k == 0)
                ref = one;
            printf("round %d %-9s %7.0f MB/s %.3f CPU-s/GiB %s\n", round, v[k].name,
                   reps * (double)sizeof buf / t / 1e6, t / (reps / 1024.0),
                   one == ref ? "same CRC" : "DIFFERENT CRC");
        }
    }
    return 0;
}
