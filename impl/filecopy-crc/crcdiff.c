/* Differential check and CRC-only microbenchmark of two builds of
 * libqubes-rpc-filecopy.so.2 loaded side by side (dlopen by full path).
 *
 * usage: crcdiff OLD_LIB NEW_LIB STREAM_MIB
 *
 * 1. every length 0..4200 at every alignment 0..64 with random 32-bit previous values;
 *    lengths within 40 bytes of 4096, 8192, 16384, 32768, 65536 at 8 alignments;
 *    zero length with a NULL and a real buffer; random previous values above 32 bits
 * 2. a STREAM_MIB MiB + 77777 byte pseudo-random stream: OLD fed 4096-byte pieces
 *    (like copy_file() before), NEW fed 65536-byte pieces (like copy_file() after),
 *    compared after every MiB and at the end, with the CPU time of each.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef unsigned long (*crc_fn)(unsigned long, const void *, size_t);

static uint64_t s = 0x243F6A8885A308D3;
static uint64_t rng(void)
{
    s ^= s << 13; s ^= s >> 7; s ^= s << 17;
    return s;
}

static double cputime(void)
{
    struct timespec t;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

static long cases, mismatches;
static void cmp(crc_fn fo, crc_fn fn, unsigned long prev, const void *buf, size_t len)
{
    unsigned long a = fo(prev, buf, len), b = fn(prev, buf, len);
    cases++;
    if (a != b && mismatches++ < 10)
        fprintf(stderr, "MISMATCH prev=0x%lx len=%zu old=0x%lx new=0x%lx\n", prev, len, a, b);
}

static crc_fn load(const char *path)
{
    void *h = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!h) {
        fprintf(stderr, "dlopen %s: %s\n", path, dlerror());
        exit(2);
    }
    crc_fn f = (crc_fn)dlsym(h, "Crc32_ComputeBuf");
    Dl_info info;
    if (!f || !dladdr((void *)f, &info)) {
        fprintf(stderr, "dlsym %s failed\n", path);
        exit(2);
    }
    printf("%s: Crc32_ComputeBuf from %s\n", path, info.dli_fname);
    return f;
}

int main(int argc, char **argv)
{
    if (argc != 4) {
        fprintf(stderr, "usage: %s OLD_LIB NEW_LIB STREAM_MIB\n", argv[0]);
        return 2;
    }
    crc_fn fo = load(argv[1]), fn = load(argv[2]);
    if (fo == fn) {
        fprintf(stderr, "both paths resolved to the same function\n");
        return 2;
    }
    long mib = atol(argv[3]);
    static unsigned char buf[(1 << 20) + 64];
    for (size_t i = 0; i < sizeof buf; i++)
        buf[i] = (unsigned char)rng();

    static const unsigned long special[] = {
        0, 1, 0xCBF43926, 0xDEADBEEF, 0xFFFFFFFF,
#if ULONG_MAX > 0xFFFFFFFF
        0x100000000, 0xFFFFFFFF00000000, ULONG_MAX,
#endif
    };
    for (size_t i = 0; i < sizeof special / sizeof special[0]; i++) {
        cmp(fo, fn, special[i], NULL, 0);
        cmp(fo, fn, special[i], buf, 0);
        cmp(fo, fn, special[i], buf, 1);
        cmp(fo, fn, special[i], buf + 3, 4093);
    }
    for (size_t a = 0; a <= 64; a++)
        for (size_t len = 0; len <= 4200; len++)
            cmp(fo, fn, (uint32_t)rng(), buf + a, len);
    static const size_t edges[] = { 4096, 8192, 16384, 32768, 65536 };
    for (size_t e = 0; e < 5; e++)
        for (size_t a = 0; a < 8; a++)
            for (size_t len = edges[e] - 40; len <= edges[e] + 40; len++)
                cmp(fo, fn, (uint32_t)rng(), buf + a, len);
#if ULONG_MAX > 0xFFFFFFFF
    for (int i = 0; i < 20000; i++)
        cmp(fo, fn, (unsigned long)rng() | 0x100000000, buf + rng() % 64, rng() % 70000);
#endif
    printf("differential: %ld cases, %ld mismatches\n", cases, mismatches);

    /* stream */
    unsigned long co = 0, cn = 0;
    double to = 0, tn = 0, t;
    long long total = 0;
    int stream_ok = 1;
    for (long m = 0; m <= mib; m++) {
        size_t len = m < mib ? (1 << 20) : 77777;
        for (size_t i = 0; i < len; i += 8) {
            uint64_t v = rng();
            memcpy(buf + i, &v, 8);
        }
        t = cputime();
        for (size_t off = 0; off < len; off += 4096)
            co = fo(co, buf + off, len - off < 4096 ? len - off : 4096);
        to += cputime() - t;
        t = cputime();
        for (size_t off = 0; off < len; off += 65536)
            cn = fn(cn, buf + off, len - off < 65536 ? len - off : 65536);
        tn += cputime() - t;
        total += len;
        if (co != cn) {
            if (stream_ok)
                fprintf(stderr, "STREAM MISMATCH after %lld bytes\n", total);
            stream_ok = 0;
        }
    }
    printf("stream: %lld bytes (%.2f GiB), old 0x%08lx new 0x%08lx, %s after every MiB\n",
           total, total / 1073741824.0, co, cn, stream_ok ? "equal" : "NOT equal");
    printf("CRC only: old %.0f MB/s %.3f CPU-s/GiB | new %.0f MB/s %.3f CPU-s/GiB | x%.1f\n",
           total / to / 1e6, to / (total / 1073741824.0), total / tn / 1e6,
           tn / (total / 1073741824.0), to / tn);
    return (mismatches || !stream_ok) ? 1 : 0;
}
