/* Real-libpulse comparison (AWS host, private pulseaudio + null sink; NOT pacat,
 * NOT Qubes): a pacat-like playback client (S16LE 44.1k stereo, tlength 4096,
 * ADJUST_LATENCY) with 3 extra idle io events (stand-ins for the 2 vchan fds +
 * QubesDB watch) run on the GLib adapter vs pa_mainloop.  A helper thread
 * signals one of the extra fds HZ times/s ("qube wrote to the vchan"); that
 * callback and the stream write callback both write whatever is writable.
 * Reports main-thread read/write syscall rates from /proc/thread-self/io.
 * Usage: pabench glib|native SECONDS HZ */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <pthread.h>
#include <glib.h>
#include <pulse/pulseaudio.h>
#include <pulse/glib-mainloop.h>

static GMainLoop *gl; static pa_mainloop *pm; static int use_glib, secs, hz;
static pa_stream *st; static pa_mainloop_api *api; static int fds[3][2];
static unsigned long nvchan, nwcb, nwrites; static unsigned long long r0, w0, bytes;
static char zeros[65536];

static void io_counts(unsigned long long *r, unsigned long long *w) {
    char line[128]; FILE *f = fopen("/proc/thread-self/io", "r"); if (!f) abort();
    while (fgets(line, sizeof line, f)) { sscanf(line, "syscr: %llu", r); sscanf(line, "syscw: %llu", w); }
    fclose(f);
}
static void feed(void) {
    size_t n; if (!st || pa_stream_get_state(st) != PA_STREAM_READY) return;
    n = pa_stream_writable_size(st); if (n == (size_t)-1 || n == 0) return;
    if (n > sizeof zeros) n = sizeof zeros;
    pa_stream_write(st, zeros, n, NULL, 0, PA_SEEK_RELATIVE); nwrites++; bytes += n;
}
static void write_cb(pa_stream *s, size_t len, void *u) { (void)s; (void)len; (void)u; nwcb++; feed(); }
static void vchan_cb(pa_mainloop_api *a, pa_io_event *e, int fd, pa_io_event_flags_t f, void *u) {
    char c; (void)a; (void)e; (void)f; (void)u; if (read(fd, &c, 1) == 1) nvchan++; feed();
}
static void end_cb(pa_mainloop_api *a, pa_time_event *e, const struct timeval *tv, void *u) {
    unsigned long long r1 = 0, w1 = 0; (void)a; (void)e; (void)tv; (void)u;
    io_counts(&r1, &w1);
    printf("%-6s hz=%d: vchan-events/s=%.0f write-cb/s=%.0f stream-writes/s=%.0f bytes/s=%.0f | main-thread read()/s=%.0f write()/s=%.0f\n",
        use_glib ? "glib" : "native", hz, (double)nvchan/secs, (double)nwcb/secs, (double)nwrites/secs, (double)bytes/secs,
        (double)(r1-r0)/secs, (double)(w1-w0)/secs);
    if (use_glib) g_main_loop_quit(gl); else pa_mainloop_quit(pm, 0);
}
static void sstate(pa_stream *s, void *u) { (void)u;
    if (pa_stream_get_state(s) == PA_STREAM_READY) {
        struct timeval tv; nvchan = nwcb = nwrites = 0; bytes = 0; io_counts(&r0, &w0);
        pa_gettimeofday(&tv); pa_timeval_add(&tv, (pa_usec_t)secs * 1000000); api->time_new(api, &tv, end_cb, NULL);
    } else if (pa_stream_get_state(s) == PA_STREAM_FAILED) { fprintf(stderr, "stream failed\n"); exit(1); }
}
static void cstate(pa_context *c, void *u) { (void)u;
    static const pa_sample_spec ss = { PA_SAMPLE_S16LE, 44100, 2 };
    static const pa_buffer_attr ba = { (uint32_t)-1, 4096, (uint32_t)-1, (uint32_t)-1, 2048 };
    if (pa_context_get_state(c) == PA_CONTEXT_READY) {
        st = pa_stream_new(c, "playback", &ss, NULL);
        pa_stream_set_state_callback(st, sstate, NULL); pa_stream_set_write_callback(st, write_cb, NULL);
        pa_stream_connect_playback(st, NULL, &ba, PA_STREAM_ADJUST_LATENCY, NULL, NULL);
    } else if (pa_context_get_state(c) == PA_CONTEXT_FAILED) { fprintf(stderr, "context failed\n"); exit(1); }
}
static void *writer(void *a) { (void)a; for (;;) { usleep(1000000 / hz); if (write(fds[0][1], "x", 1) != 1) abort(); } return NULL; }
int main(int argc, char **argv) {
    pa_context *c; pthread_t t;
    if (argc < 4) return 2;
    use_glib = !strcmp(argv[1], "glib"); secs = atoi(argv[2]); hz = atoi(argv[3]);
    if (use_glib) { gl = g_main_loop_new(NULL, FALSE); api = pa_glib_mainloop_get_api(pa_glib_mainloop_new(g_main_loop_get_context(gl))); }
    else { pm = pa_mainloop_new(); api = pa_mainloop_get_api(pm); }
    for (int i = 0; i < 3; i++) { if (pipe(fds[i])) return 2; api->io_new(api, fds[i][0], PA_IO_EVENT_INPUT, vchan_cb, NULL); }
    c = pa_context_new(api, "pabench"); pa_context_set_state_callback(c, cstate, NULL);
    if (pa_context_connect(c, NULL, PA_CONTEXT_NOAUTOSPAWN, NULL) < 0) return 1;
    if (hz > 0) pthread_create(&t, NULL, writer, NULL);
    if (use_glib) g_main_loop_run(gl); else pa_mainloop_run(pm, NULL);
    return 0;
}
