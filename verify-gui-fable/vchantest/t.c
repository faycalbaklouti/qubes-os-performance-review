/* Mock of libxenvchan write-side semantics (Xen stable-4.19 tools/libs/vchan/io.c:175-197,254-282)
 * to compare stock and patched gui-common/txrx-vchan.c write_data(). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include <libvchan.h>
#include <double-buffer.h>
#include "txrx.h"
#define RING 4096
static unsigned char *out; static size_t outlen, outcap; static unsigned char *in; static size_t inlen, incap; static long n_mismatch;
static int used, blocking = 1, armed, is_open = 1;
static long n_arm, n_write, n_wouldblock, n_partial;
struct libvchan { int x; };
static int space(void) { return RING - used; }
static int fast_space(size_t req) { if ((size_t)space() >= req) return space(); if (!armed) n_arm++; armed = 1; return space(); }
int libvchan_buffer_space(libvchan_t *c) { (void)c; if (!armed) n_arm++; armed = 1; return space(); }
static void emit(const void *d, size_t s) { if (outlen + s > outcap) { outcap = (outlen + s) * 2; out = realloc(out, outcap); } if (outlen + s > inlen || memcmp(in + outlen, d, s)) n_mismatch++; memcpy(out + outlen, d, s); outlen += s; used += s; }
int libvchan_write(libvchan_t *c, const void *d, size_t s) {
    (void)c; n_write++;
    if (!is_open) return -1;
    if (blocking) {
        int a = fast_space(s);
        if ((size_t)a < s) { n_wouldblock++; fprintf(stderr, "BLOCKING write of %zu with %d space: daemon would block\n", s, a); abort(); }
        emit(d, s); return s;
    }
    int a = fast_space(s);
    if (s > (size_t)a) { s = a; n_partial++; }
    if (s == 0) return 0;
    emit(d, s); return s;
}
void libvchan_set_blocking(libvchan_t *c, bool b) { (void)c; blocking = b; }
int libvchan_read(libvchan_t *c, void *d, size_t s) { (void)c; (void)d; (void)s; return -1; }
int libvchan_data_ready(libvchan_t *c) { (void)c; return 0; }
int libvchan_is_open(libvchan_t *c) { (void)c; return is_open; }
int libvchan_fd_for_select(libvchan_t *c) { (void)c; return -1; }
int libvchan_wait(libvchan_t *c) { (void)c; return 0; }
void libvchan_close(libvchan_t *c) { (void)c; }
/* peer consumes n bytes: do_recv -> send_notify(VCHAN_NOTIFY_READ) */
static long n_evt;
static int consume(int n) { if (n > used) n = used; if (!n) return 0; used -= n; if (armed) { armed = 0; n_evt++; return 1; } return 0; }
int main(int argc, char **argv) {
    unsigned seed = argc > 1 ? atoi(argv[1]) : 1; long iters = argc > 2 ? atol(argv[2]) : 200000;
    struct libvchan v; long lost_wakeup = 0, msgs = 0;
    srand(seed); double_buffer_init();
    for (long i = 0; i < iters; i++) {
        int light = argc > 3; int r = light ? (i & 1) * 60 : rand() % 100;
        if (r < 50) { /* dom0 sends a message: header + body, like write_message() */
            char hdr[12], body[4096 * 3]; int bl = light ? 16 : (rand() % 20 == 0) ? rand() % (int)sizeof(body) : rand() % 64;
            for (int k = 0; k < 12; k++) hdr[k] = rand();
            for (int k = 0; k < bl; k++) body[k] = rand();
            if (inlen + 12 + bl > incap) { incap = (inlen + 12 + bl) * 2; in = realloc(in, incap); }
            memcpy(in + inlen, hdr, 12); memcpy(in + inlen + 12, body, bl); inlen += 12 + bl;
            real_write_message(&v, hdr, 12, body, bl); msgs++;
            assert(blocking == 1);
        } else if (r < 85) { /* agent reads; if it signalled, dom0 main loop runs its flush */
            int woke = consume(light ? RING : rand() % 3 ? rand() % 128 : rand() % RING);
            if (woke) { write_data(&v, NULL, 0); assert(blocking == 1); }
        } else { /* dom0 main loop iteration for another reason (X event) */
            write_data(&v, NULL, 0);
        }
        /* invariants: bytes on the ring are an exact prefix of what was queued, in order */
        assert(outlen <= inlen && n_mismatch == 0);
        assert(outlen + (size_t)double_buffer_datacount() == inlen);
        /* liveness: data left in the double buffer => a "data consumed" signal is armed,
         * unless the ring is empty AND nothing is armed (would be a lost wakeup) */
        if (double_buffer_datacount() > 0 && !armed) lost_wakeup++;
    }
    /* drain */
    for (int k = 0; k < 100000 && (used || double_buffer_datacount()); k++) { if (consume(RING)) write_data(&v, NULL, 0); }
    assert(outlen == inlen && memcmp(out, in, inlen) == 0 && double_buffer_datacount() == 0);
    printf("seed=%u msgs=%ld bytes=%zu identical_stream=yes lost_wakeup_states=%ld notify_armed=%ld evtchn_from_agent=%ld vchan_writes=%ld partial_writes=%ld\n",
           seed, msgs, inlen, lost_wakeup, n_arm, n_evt, n_write, n_partial);
    return lost_wakeup != 0;
}
