/* Fable verifier: independent differential check of Crc32_ComputeBuf in three builds
 * (upstream main, slicing-by-8 branch, slicing-by-4 branch) + bitwise reference + zlib. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>
typedef unsigned long (*crc_fn)(unsigned long, const void *, size_t);
static crc_fn f[3]; static const char *nm[3] = {"up", "s8", "s4"};
static unsigned long long cases, mism;
static uint64_t s = 0x243F6A8885A308D3ULL;
static uint64_t rnd(void){ s ^= s << 13; s ^= s >> 7; s ^= s << 17; return s; }
static unsigned long ref(unsigned long crc, const unsigned char *b, size_t n){
    crc ^= 0xFFFFFFFF;
    for (size_t i = 0; i < n; i++){ crc ^= b[i]; for (int k = 0; k < 8; k++) crc = (crc & 1) ? (crc >> 1) ^ 0xEDB88320UL : crc >> 1; }
    return crc ^ 0xFFFFFFFF;
}
static void cmp(unsigned long prev, const unsigned char *b, size_t n, int useref, const char *what){
    unsigned long r0 = f[0](prev, b, n), r1 = f[1](prev, b, n), r2 = f[2](prev, b, n);
    cases++;
    int bad = (r0 != r1) || (r0 != r2);
    if (useref && ref(prev, b, n) != r0) bad = 1;
    if (useref == 2 && prev <= 0xFFFFFFFF && (unsigned long)crc32_z(prev, b, n) != r0) bad = 1;
    if (bad && mism++ < 5) printf("MISMATCH %s prev=%#lx len=%zu up=%#lx s8=%#lx s4=%#lx\n", what, prev, n, r0, r1, r2);
}
int main(int argc, char **argv){
    if (argc != 4) return 2;
    for (int i = 0; i < 3; i++){
        void *h = dlopen(argv[1 + i], RTLD_NOW | RTLD_LOCAL); if (!h){ puts(dlerror()); return 2; }
        f[i] = (crc_fn)dlsym(h, "Crc32_ComputeBuf"); if (!f[i]) return 2;
    }
    if (f[0] == f[1] || f[1] == f[2] || f[0] == f[2]){ puts("same function loaded twice"); return 2; }
    size_t N = 1 << 16; unsigned char *raw = malloc(N + 64), *b = raw;
    for (size_t i = 0; i < N + 64; i++) raw[i] = rnd();
    /* 1. zero length, NULL and non-NULL, special and random previous values */
    unsigned long sp[] = {0, 1, 0xFFFFFFFF, 0x80000000, 0x100000000UL, 0xFFFFFFFF00000000UL, ~0UL, 0x1FFFFFFFFUL, 0xFFFFFFFEFFFFFFFFUL};
    for (size_t i = 0; i < sizeof sp / sizeof *sp; i++){
        for (int k = 0; k < 3; k++) if (f[k](sp[i], NULL, 0) != sp[i]){ mism++; printf("NULL/0 %s prev=%#lx -> %#lx\n", nm[k], sp[i], f[k](sp[i], NULL, 0)); }
        for (size_t n = 0; n <= 40; n++) cmp(sp[i], b + 3, n, 1, "special");
    }
    for (int i = 0; i < 100000; i++){ unsigned long p = rnd(); if (i & 1) p &= 0xFFFFFFFF;
        for (int k = 0; k < 3; k++) { if (f[k](p, NULL, 0) != p || f[k](p, b, 0) != p) mism++; }
        cases++; }
    /* 2. every single table entry in isolation: register 0, one byte v at position j, zeros elsewhere */
    for (int j = 0; j < 16; j++) for (int v = 0; v < 256; v++){ unsigned char m[16] = {0}; m[j] = v;
        for (size_t n = j + 1; n <= 16; n++) cmp(0xFFFFFFFF, m, n, 2, "single-entry"); }
    /* 3. every pair (register low byte, data byte) at every position of a step: mixed indices */
    for (int j = 0; j < 8; j++) for (int v = 0; v < 256; v++) for (int w = 0; w < 256; w += 17){ unsigned char m[9]; memset(m, w, 9); m[j] = v;
        cmp(0x01010101UL * (unsigned)w, m, 8, 1, "pair"); cmp(rnd() & 0xFFFFFFFF, m, 9, 1, "pair9"); }
    /* 4. all lengths 0..1100 at alignments 0..16, random 32-bit and 64-bit previous values */
    for (size_t a = 0; a <= 16; a++) for (size_t n = 0; n <= 1100; n++){
        cmp(rnd() & 0xFFFFFFFF, b + a, n, 2, "len/align"); cmp(rnd() | 0x100000000UL, b + a, n, 1, "len/align wide"); }
    /* 5. lengths near 4 KiB / 64 KiB chunk sizes */
    size_t near[] = {4096, 65536};
    for (int q = 0; q < 2; q++) for (long d = -20; d <= 20; d++) for (size_t a = 0; a < 8; a++) if (near[q] + d + a <= N + 64)
        cmp(rnd() & 0xFFFFFFFF, b + a, near[q] + d, 2, "near");
    /* 6. structured data */
    unsigned char *z = calloc(1, 70000);
    for (int pat = 0; pat < 4; pat++){
        for (size_t i = 0; i < 70000; i++) z[i] = pat == 0 ? 0 : pat == 1 ? 0xFF : pat == 2 ? (unsigned char)i : (unsigned char)("the quick brown fox "[i % 20]);
        for (size_t n = 0; n < 70000; n += 997) cmp(pat ? rnd() & 0xFFFFFFFF : 0, z, n, 2, "structured");
    }
    /* 7. exact-size heap buffers (run under ASan too) */
    for (size_t n = 1; n <= 200; n++){ unsigned char *e = malloc(n); for (size_t i = 0; i < n; i++) e[i] = rnd(); cmp(rnd() & 0xFFFFFFFF, e, n, 1, "exact"); free(e); }
    /* 8. chained: 192 MiB stream, each build with its own random split, compared every 1 MiB and with zlib */
    unsigned long c[3] = {0, 0, 0}; uLong zc = 0; size_t per = 1 << 20; unsigned char *blk = malloc(per);
    for (int mb = 0; mb < 192; mb++){
        for (size_t i = 0; i < per; i += 8){ uint64_t r = rnd(); memcpy(blk + i, &r, 8); }
        for (int k = 0; k < 3; k++){ size_t off = 0; while (off < per){ size_t p = k == 0 ? 4096 : k == 1 ? 65536 : 1 + rnd() % 70000; if (p > per - off) p = per - off; c[k] = f[k](c[k], blk + off, p); off += p; } }
        zc = crc32_z(zc, blk, per); cases++;
        if (c[0] != c[1] || c[0] != c[2] || c[0] != zc){ if (mism++ < 5) printf("MISMATCH chained at %d MiB\n", mb + 1); }
    }
    printf("cases=%llu mismatches=%llu chained192MiB=%#lx zlib=%#lx\n", cases, mism, c[0], (unsigned long)zc);
    return mism != 0;
}
