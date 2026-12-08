/* Source-bound test of gui-daemon/trayicon.c tint_tray_and_update(): the REAL stock or patched trayicon.c is
 * compiled unmodified and linked against this mock of the few X calls it makes.  The mock X server enforces the
 * request bounds a real server enforces (ShmPutImage source rectangle inside the segment image -> BadValue,
 * GetImage rectangle inside the drawable -> BadMatch) and records exactly which window pixels are written. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <xcb/xcb.h>
#include <xcb/shm.h>
#include "xside.h"
#include "trayicon.h"

static uint32_t *seg; static int seg_w, seg_h;         /* the qube-controlled image */
static uint32_t *win; static int win_w, win_h;         /* dom0 tray window contents */
static struct { uint32_t *d; int w, h; int live; } pm; /* the one temporary pixmap */
static long xerrors, uploaded_px, put_px, leaks;
#define SENT 0xdeadbeefu

Pixmap XCreatePixmap(Display *d, Drawable dr, unsigned w, unsigned h, unsigned depth) {
    (void)d; (void)dr;
    if (w == 0 || h == 0 || depth != 24) xerrors++;
    if (pm.live) leaks++;
    pm.w = w; pm.h = h; pm.live = 1; pm.d = malloc((size_t)w * h * 4);
    for (size_t i = 0; i < (size_t)w * h; i++) pm.d[i] = 0x00abcdef; /* undefined contents */
    return 77;
}
int XFreePixmap(Display *d, Pixmap p) { (void)d; if (p != 77 || !pm.live) xerrors++; free(pm.d); pm.d = NULL; pm.live = 0; return 1; }
xcb_void_cookie_t xcb_shm_put_image(xcb_connection_t *c, xcb_drawable_t dr, xcb_gcontext_t gc, uint16_t tw, uint16_t th,
        uint16_t sx, uint16_t sy, uint16_t sw, uint16_t sh, int16_t dx, int16_t dy, uint8_t depth, uint8_t fmt,
        uint8_t send_event, xcb_shm_seg_t shmseg, uint32_t off) {
    (void)c; (void)gc; (void)send_event; (void)shmseg; xcb_void_cookie_t ck = { 1 };
    if (dr != 77 || tw != seg_w || th != seg_h || depth != 24 || fmt != XCB_IMAGE_FORMAT_Z_PIXMAP || off != 0) xerrors++;
    if ((int)sx + sw > tw || (int)sy + sh > th) { xerrors++; return ck; } /* BadValue */
    uploaded_px += (long)sw * sh;
    for (int y = 0; y < sh; y++) for (int x = 0; x < sw; x++) {
        int px = dx + x, py = dy + y;
        if (px < 0 || py < 0 || px >= pm.w || py >= pm.h) continue; /* clipped */
        pm.d[(size_t)py * pm.w + px] = seg[(size_t)(sy + y) * seg_w + sx + x] & 0xffffff; /* depth 24 */
    }
    return ck;
}
XImage *XGetImage(Display *d, Drawable dr, int x, int y, unsigned w, unsigned h, unsigned long mask, int fmt) {
    (void)d;
    if (dr != 77 || fmt != ZPixmap || mask != 0xFFFFFFFF) xerrors++;
    if (x < 0 || y < 0 || x + (int)w > pm.w || y + (int)h > pm.h) { xerrors++; return NULL; } /* BadMatch */
    XImage *im = calloc(1, sizeof(*im));
    im->width = w; im->height = h; im->format = ZPixmap; im->byte_order = LSBFirst; im->bitmap_unit = 32;
    im->bitmap_bit_order = LSBFirst; im->bitmap_pad = 32; im->depth = 24; im->bits_per_pixel = 32;
    im->bytes_per_line = w * 4; im->red_mask = 0xff0000; im->green_mask = 0xff00; im->blue_mask = 0xff;
    im->data = malloc((size_t)w * h * 4);
    for (unsigned yy = 0; yy < h; yy++) memcpy(im->data + (size_t)yy * w * 4, pm.d + (size_t)(y + yy) * pm.w + x, (size_t)w * 4);
    if (!XInitImage(im)) abort();
    return im;
}
int XPutImage(Display *d, Drawable dr, GC gc, XImage *im, int sx, int sy, int dx, int dy, unsigned w, unsigned h) {
    (void)d; (void)gc;
    if (dr != 42) xerrors++;
    if (sx < 0 || sy < 0 || sx + (int)w > im->width || sy + (int)h > im->height) xerrors++;
    for (unsigned y = 0; y < h; y++) for (unsigned x = 0; x < w; x++) {
        int px = dx + x, py = dy + y;
        if (px < 0 || py < 0 || px >= win_w || py >= win_h) { xerrors++; continue; }
        win[(size_t)py * win_w + px] = XGetPixel(im, sx + x, sy + y) & 0xffffff; put_px++;
    }
    return 0;
}

static uint64_t fnv(uint64_t h, const void *p, size_t n) { const unsigned char *c = p; while (n--) { h ^= *c++; h *= 1099511628211ull; } return h; }
static uint64_t rs = 88172645463325252ull;
static uint32_t rnd(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return (uint32_t)(rs >> 16); }

int main(int argc, char **argv) {
    static const uint32_t labels[] = { 0xcc0000, 0xf57900, 0xedd400, 0x73d216, 0x555555, 0x3465a4, 0x75507b, 0x000000, /* the 8 Qubes labels */
                                       0xffffff, 0x123456, 0x00ff7f, 0x808080, 0xfe0101, 0x010203 };            /* custom */
    Ghandles g; struct windowdata w; uint64_t h = 1469598103934665603ull; long calls = 0;
    int exhaustive = argc > 1 && !strcmp(argv[1], "all");
    memset(&g, 0, sizeof g); memset(&w, 0, sizeof w);
    w.local_winid = 42; w.shmseg = 5;
    for (size_t li = 0; li < sizeof labels / sizeof *labels; li++)
      for (int red = 0; red < 2; red++) for (int wh = 0; wh < 2; wh++) {
        g.label_color_rgb = labels[li]; g.trayicon_tint_reduce_saturation = red; g.trayicon_tint_whitehack = wh;
        g.trayicon_mode = TRAY_TINT;
        init_tray_tint(&g);                         /* as mkghandles() does once per process */
        if (exhaustive) {                           /* every 24-bit colour through the real function, full-area update */
            seg_w = win_w = 8192; seg_h = win_h = 2048;
            seg = malloc((size_t)seg_w * seg_h * 4); win = malloc((size_t)win_w * win_h * 4);
            for (uint32_t p = 0; p < 0x1000000; p++) { seg[p] = p | (rnd() & 0xff000000); win[p] = SENT; }
            w.image_width = seg_w; w.image_height = seg_h;
            tint_tray_and_update(&g, &w, 0, 0, seg_w, seg_h); calls++;
            h = fnv(h, win, (size_t)win_w * win_h * 4);
            free(seg); free(win);
        }
        for (int it = 0; it < (exhaustive ? 20 : 400); it++) { /* partial updates of small icons, every in-bounds rectangle class */
            seg_w = win_w = 1 + rnd() % 64; seg_h = win_h = 1 + rnd() % 64;
            seg = malloc((size_t)seg_w * seg_h * 4); win = malloc((size_t)win_w * win_h * 4);
            for (int i = 0; i < seg_w * seg_h; i++) {
                uint32_t r = rnd() % 8; seg[i] = r == 0 ? 0xffffff : r == 1 ? 0 : r == 2 ? (rnd() & 0xff) * 0x010101 : rnd();
                win[i] = SENT;
            }
            w.image_width = seg_w; w.image_height = seg_h;
            for (int k = 0; k < 6; k++) {
                int x = rnd() % seg_w, y = rnd() % seg_h, ww = 1 + rnd() % (seg_w - x), hh = 1 + rnd() % (seg_h - y);
                if (k == 0) { x = y = 0; ww = seg_w; hh = seg_h; }
                if (k == 1) { x = seg_w - 1; y = seg_h - 1; ww = hh = 1; }
                tint_tray_and_update(&g, &w, x, y, ww, hh); calls++;
                h = fnv(h, &x, 4); h = fnv(h, win, (size_t)win_w * win_h * 4);
            }
            free(seg); free(win);
        }
      }
    printf("calls=%ld window_hash=%016llx put_pixels=%ld uploaded_pixels=%ld xerrors=%ld pixmap_leaks=%ld live_pixmap=%d\n",
           calls, (unsigned long long)h, put_px, uploaded_px, xerrors, leaks, pm.live);
    return xerrors || leaks || pm.live;
}
