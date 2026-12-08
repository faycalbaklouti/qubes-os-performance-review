/* Exhaustive equivalence test + microbenchmark for qubes-gui-daemon tray tinting.
 * rgb_to_hls/v/hls_to_rgb are copied verbatim from gui-daemon/trayicon.c
 * (QubesOS/qubes-gui-daemon @ 4d8c2519ec70). */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static inline double max3(double a, double b, double c) {
    double r = a;
    if (b > r)
        r = b;
    if (c > r)
        r = c;
    return r;
}
static inline double min3(double a, double b, double c) {
    double r = a;
    if (b < r)
        r = b;
    if (c < r)
        r = c;
    return r;
}
static void rgb_to_hls(uint32_t rgb, double *out_h, double *out_l, double *out_s) {
    double r, g, b;
    double maxc, minc, l, h, s, rc, gc, bc;
    r = ((rgb >> 16) & 0xff) * 1.0 / 255.0;
    g = ((rgb >>  8) & 0xff) * 1.0 / 255.0;
    b = ((rgb >>  0) & 0xff) * 1.0 / 255.0;
    maxc = max3(r, g, b);
    minc = min3(r, g, b);
    l = (minc+maxc)/2.0;
    if (minc == maxc) {
        *out_h = 0.0;
        *out_l = l;
        *out_s = 0.0;
        return;
    }
    if (l <= 0.5) {
        s = (maxc-minc) / (maxc+minc);
    } else {
        s = (maxc-minc) / (2.0-maxc-minc);
    }
    rc = (maxc-r) / (maxc-minc);
    gc = (maxc-g) / (maxc-minc);
    bc = (maxc-b) / (maxc-minc);
    if (r == maxc) {
        h = bc-gc;
    } else if (g == maxc) {
        h = 2.0+rc-bc;
    } else {
        h = 4.0+gc-rc;
    }
    h = (h/6.0) - floor(h/6.0);
    *out_h = h;
    *out_l = l;
    *out_s = s;
}
static uint8_t v(double m1, double m2, double hue) {
    hue = hue - floor(hue);
    if (hue < 1.0/6.0)
        return (m1 + (m2-m1)*hue*6.0) * 0xff;
    if (hue < 0.5)
        return (m2) * 0xff;
    if (hue < 2.0/3.0)
        return (m1 + (m2-m1)*(2.0/3.0-hue)*6.0) * 0xff;
    return m1 * 0xff;
}
static uint32_t hls_to_rgb(double h, double l, double s) {
    double m1, m2;
    if (s == 0.0)
        return
            (int)(l * 0xff) << 16 |
            (int)(l * 0xff) <<  8 |
            (int)(l * 0xff) <<  0;
    if (l <= 0.5)
        m2 = l * (1.0+s);
    else
        m2 = l+s-(l*s);
    m1 = 2.0*l - m2;
    return
        (uint32_t)v(m1, m2, h+1.0/3.0) << 16 |
        (uint32_t)v(m1, m2, h)         <<  8 |
        (uint32_t)v(m1, m2, h-1.0/3.0) <<  0;
}

/* current per-pixel code path of tint_tray_and_update() */
static double tint_h, tint_s;
static int whitehack;
static uint32_t tint_ref(uint32_t pixel) {
    double h_ignore, l, s_ignore;
    if (whitehack && pixel == 0xffffff)
        return 0xfefefe;
    rgb_to_hls(pixel, &h_ignore, &l, &s_ignore);
    return hls_to_rgb(tint_h, l, tint_s);
}

/* proposed: the output depends only on (min, max) of the 8-bit channels,
 * so precompute it once per qubes-guid process (label colour is fixed). */
static uint32_t lut[256][256];
static uint32_t lut_sum[511];
static void lut_init(void) {
    for (int mn = 0; mn < 256; mn++)
        for (int mx = mn; mx < 256; mx++) {
            double h_ignore, l, s_ignore;
            rgb_to_hls((uint32_t)mx << 16 | (uint32_t)mn << 8 | (uint32_t)mn, &h_ignore, &l, &s_ignore);
            lut[mn][mx] = hls_to_rgb(tint_h, l, tint_s);
        }
    for (int sum = 0; sum < 511; sum++) {
        int mx = sum > 255 ? 255 : sum, mn = sum - mx;
        double h_ignore, l, s_ignore;
        rgb_to_hls((uint32_t)mx << 16 | (uint32_t)mn << 8 | (uint32_t)mn, &h_ignore, &l, &s_ignore);
        lut_sum[sum] = hls_to_rgb(tint_h, l, tint_s);
    }
}
static unsigned long sum_mismatch;
static inline uint32_t tint_lut_sum(uint32_t pixel) {
    if (whitehack && pixel == 0xffffff)
        return 0xfefefe;
    uint32_t r = (pixel >> 16) & 0xff, g = (pixel >> 8) & 0xff, b = pixel & 0xff;
    uint32_t mx = r > g ? r : g; if (b > mx) mx = b;
    uint32_t mn = r < g ? r : g; if (b < mn) mn = b;
    return lut_sum[mn + mx];
}
static inline uint32_t tint_lut(uint32_t pixel) {
    if (whitehack && pixel == 0xffffff)
        return 0xfefefe;
    uint32_t r = (pixel >> 16) & 0xff, g = (pixel >> 8) & 0xff, b = pixel & 0xff;
    uint32_t mx = r > g ? r : g; if (b > mx) mx = b;
    uint32_t mn = r < g ? r : g; if (b < mn) mn = b;
    return lut[mn][mx];
}
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec * 1e-9; }

int main(void) {
    /* Qubes label colours (qubes-core-admin labels) */
    static const uint32_t labels[] = { 0xcc0000, 0xf57900, 0xedd400, 0x73d216, 0x555555, 0x3465a4, 0x75507b, 0x000000, 0xffffff, 0x123456 };
    unsigned long mismatches = 0, checked = 0;
    for (size_t li = 0; li < sizeof(labels) / sizeof(labels[0]); li++)
        for (int reduce = 0; reduce < 2; reduce++)
            for (whitehack = 0; whitehack < 2; whitehack++) {
                double l_ignore;
                rgb_to_hls(labels[li], &tint_h, &l_ignore, &tint_s);
                if (reduce) tint_s *= 0.5;
                lut_init();
                for (uint32_t p = 0; p < 0x1000000; p++) {
                    checked++;
                    if (tint_ref(p) != tint_lut_sum(p)) sum_mismatch++;
                    if (tint_ref(p) != tint_lut(p)) {
                        if (mismatches++ < 5)
                            fprintf(stderr, "MISMATCH label=%06x reduce=%d white=%d pixel=%06x ref=%06x lut=%06x\n",
                                    labels[li], reduce, whitehack, p, tint_ref(p), tint_lut(p));
                    }
                }
            }
    printf("sum-indexed 511-entry LUT mismatches: %lu\n", sum_mismatch);
    printf("exhaustive check: %lu pixels (all 2^24 RGB x %zu labels x reduce_saturation x whitehack): %lu mismatches\n",
           checked, sizeof(labels) / sizeof(labels[0]), mismatches);
    /* microbenchmark on a pseudo-random 48x48 "icon", repeated */
    double l_ignore; rgb_to_hls(0xf57900, &tint_h, &l_ignore, &tint_s); whitehack = 0;
    double t0 = now(); lut_init(); double tl = now() - t0;
    enum { N = 48 * 48, REP = 20000 };
    static uint32_t img[N], out[N];
    uint32_t x = 12345;
    for (int i = 0; i < N; i++) { x = x * 1103515245u + 12345u; img[i] = x >> 8; }
    volatile uint32_t sink = 0;
    t0 = now(); for (int r = 0; r < REP; r++) { for (int i = 0; i < N; i++) out[i] = tint_ref(img[i] ^ r); sink ^= out[r % N]; } double tr = now() - t0;
    t0 = now(); for (int r = 0; r < REP; r++) { for (int i = 0; i < N; i++) out[i] = tint_lut(img[i] ^ r); sink ^= out[r % N]; } double tq = now() - t0;
    printf("per-pixel: current %.1f ns, LUT %.1f ns; 48x48 icon: current %.1f us, LUT %.1f us; one-time LUT build %.2f ms (sink %u)\n",
           tr / REP / N * 1e9, tq / REP / N * 1e9, tr / REP * 1e6, tq / REP * 1e6, tl * 1e3, sink);
    return mismatches != 0;
}
