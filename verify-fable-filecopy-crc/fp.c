/* Fable verifier: cache-line footprint MODEL of the three CRC loops (not an attack, not a measurement).
 * Lines are 64 bytes; table bases 64-byte aligned as in the builds checked (crcTable.0 at 0x42c0).
 * byte loop: 1 table x 256 x 8 bytes = 32 lines (line = index>>3)
 * slice-4:   4 tables x 256 x 4 bytes = 16 lines each (line = index>>4)
 * slice-8:   8 tables, same geometry; T7..T4 indexed by register^data, T3..T0 by data only.
 * For each window size W: how many windows do NOT touch every line of a table group, and the mean
 * number of lines touched; over the whole input: chi-square of the per-line access counts against
 * uniform (expected about df for a data-independent pattern). */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint32_t T[8][256];
static void init(void){
    for (uint32_t n = 0; n < 256; n++){ uint32_t c = n; for (int k = 0; k < 8; k++) c = (c & 1) ? (c >> 1) ^ 0xEDB88320u : c >> 1; T[0][n] = c; }
    for (int k = 1; k < 8; k++) for (int n = 0; n < 256; n++) T[k][n] = (T[k-1][n] >> 8) ^ T[0][T[k-1][n] & 0xFF];
}
/* groups: 0 byte loop (32 lines) | 1..4 slice-4 T3..T0 (16 each) | 5..8 slice-8 T7..T4 (mixed) | 9..12 slice-8 T3..T0 (data only) */
#define NG 13
static const int nl[NG] = {32,16,16,16,16,16,16,16,16,16,16,16,16};
static uint32_t mask[NG]; static unsigned long long cnt[NG][32];
static inline void touch(int g, unsigned line){ mask[g] |= 1u << line; cnt[g][line]++; }
int main(int argc, char **argv){
    if (argc < 3) return 2;
    init();
    FILE *fp = fopen(argv[1], "rb"); if (!fp) return 2;
    size_t cap = 64u << 20, n; unsigned char *d = malloc(cap); n = fread(d, 1, cap, fp); fclose(fp);
    n &= ~(size_t)7;
    uint32_t seed = (uint32_t)strtoul(argv[2], NULL, 0);          /* register at the start of the file data */
    static const size_t Ws[] = {64, 256, 512, 1024, 2048, 4096, 65536};
    printf("%-22s %8zu bytes, register at start %#x\n", argv[1], n, seed);
    for (size_t wi = 0; wi < sizeof Ws / sizeof *Ws; wi++){
        size_t W = Ws[wi]; if (n < W) break;
        uint32_t cb = seed, c4 = seed, c8 = seed; unsigned long long nw = 0, notfull[4] = {0}, lines[4] = {0};
        memset(cnt, 0, sizeof cnt);
        for (size_t off = 0; off + W <= n; off += W){
            memset(mask, 0, sizeof mask);
            for (size_t i = off; i < off + W; i += 8){
                const unsigned char *p = d + i;
                for (int j = 0; j < 8; j++){ unsigned x = (cb ^ p[j]) & 0xFF; touch(0, x >> 3); cb = (cb >> 8) ^ T[0][x]; }
                for (int h = 0; h < 8; h += 4){ unsigned x0 = (c4 ^ p[h]) & 0xFF, x1 = ((c4 >> 8) ^ p[h+1]) & 0xFF, x2 = ((c4 >> 16) ^ p[h+2]) & 0xFF, x3 = (c4 >> 24) ^ p[h+3];
                    touch(1, x0 >> 4); touch(2, x1 >> 4); touch(3, x2 >> 4); touch(4, x3 >> 4); c4 = T[3][x0] ^ T[2][x1] ^ T[1][x2] ^ T[0][x3]; }
                { unsigned x0 = (c8 ^ p[0]) & 0xFF, x1 = ((c8 >> 8) ^ p[1]) & 0xFF, x2 = ((c8 >> 16) ^ p[2]) & 0xFF, x3 = (c8 >> 24) ^ p[3];
                  touch(5, x0 >> 4); touch(6, x1 >> 4); touch(7, x2 >> 4); touch(8, x3 >> 4);
                  touch(9, p[4] >> 4); touch(10, p[5] >> 4); touch(11, p[6] >> 4); touch(12, p[7] >> 4);
                  c8 = T[7][x0] ^ T[6][x1] ^ T[5][x2] ^ T[4][x3] ^ T[3][p[4]] ^ T[2][p[5]] ^ T[1][p[6]] ^ T[0][p[7]]; }
            }
            if (cb != c4 || cb != c8){ puts("MODEL BUG: registers differ"); return 1; }
            nw++;
            /* summary groups: 0 = byte loop, 1 = slice-4 (all 64 lines), 2 = slice-8 mixed (64), 3 = slice-8 data-only (64) */
            int l0 = __builtin_popcount(mask[0]), l1 = 0, l2 = 0, l3 = 0;
            for (int g = 1; g <= 4; g++) l1 += __builtin_popcount(mask[g]);
            for (int g = 5; g <= 8; g++) l2 += __builtin_popcount(mask[g]);
            for (int g = 9; g <= 12; g++) l3 += __builtin_popcount(mask[g]);
            lines[0] += l0; lines[1] += l1; lines[2] += l2; lines[3] += l3;
            notfull[0] += l0 != 32; notfull[1] += l1 != 64; notfull[2] += l2 != 64; notfull[3] += l3 != 64;
        }
        printf("  W=%-6zu windows=%-7llu not-all-lines: byte %llu  s4 %llu  s8mixed %llu  s8data %llu | mean lines: byte %.1f/32  s4 %.1f/64  s8mixed %.1f/64  s8data %.1f/64\n",
               W, nw, notfull[0], notfull[1], notfull[2], notfull[3], (double)lines[0]/nw, (double)lines[1]/nw, (double)lines[2]/nw, (double)lines[3]/nw);
        if (wi == 0){
            double chi[4] = {0}; int df[4] = {31, 60, 60, 60};
            for (int g = 0; g < NG; g++){ double tot = 0; for (int l = 0; l < nl[g]; l++) tot += cnt[g][l]; double e = tot / nl[g];
                int s = g == 0 ? 0 : g <= 4 ? 1 : g <= 8 ? 2 : 3;
                for (int l = 0; l < nl[g]; l++) chi[s] += (cnt[g][l] - e) * (cnt[g][l] - e) / e; }
            printf("  chi-square of line use vs uniform: byte %.0f (df %d)  s4 %.0f (df %d)  s8mixed %.0f (df %d)  s8data %.0f (df %d)\n", chi[0], df[0], chi[1], df[1], chi[2], df[2], chi[3], df[3]);
            printf("  s8 data-only tables, share of accesses per line (T3 = bytes at offset 4 mod 8): ");
            { double tot = 0; for (int l = 0; l < 16; l++) tot += cnt[9][l]; for (int l = 0; l < 16; l++) printf("%.0f%% ", 100.0 * cnt[9][l] / tot); puts(""); }
        }
    }
    return 0;
}
