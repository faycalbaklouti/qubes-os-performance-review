/* Microbenchmark: per-event syscall overhead of libpulse's GLib main loop
 * adapter (what pacat-simple-vchan uses) versus libpulse's own pa_mainloop.
 *
 * Setup mimics pacat-simple-vchan: NFD file descriptors registered as
 * pa_io_events (pacat has the two vchan event channels, the QubesDB watch
 * socket and the PulseAudio socket), one of them signalled EVENTS times by a
 * helper thread (like vchan notifications from a qube).  With "defer", each
 * event also enables a defer event, as libpulse does for every packet it
 * sends (pa_stream_write()).  The main thread's read/write syscall counts are
 * taken from /proc/thread-self/io.
 *
 * Usage: loopbench glib|native [defer] */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <pthread.h>
#include <glib.h>
#include <pulse/mainloop.h>
#include <pulse/glib-mainloop.h>

#define NFD 5
#define EVENTS 2000

static int fds[NFD][2];
static int got;
static int use_glib, use_defer;
static GMainLoop *gl;
static pa_mainloop *pm;
static pa_defer_event *defer;

static void defer_cb(pa_mainloop_api *a, pa_defer_event *e, void *u)
{
    (void)u;
    a->defer_enable(e, 0);
}

static void io_cb(pa_mainloop_api *a, pa_io_event *e, int fd, pa_io_event_flags_t f, void *u)
{
    char c;
    (void)e; (void)f; (void)u;
    if (read(fd, &c, 1) == 1)
        got++;
    if (use_defer)
        a->defer_enable(defer, 1);
    if (got == EVENTS) {
        if (use_glib)
            g_main_loop_quit(gl);
        else
            pa_mainloop_quit(pm, 0);
    }
}

static void *writer(void *arg)
{
    (void)arg;
    for (int i = 0; i < EVENTS; i++) {
        usleep(1000);
        if (write(fds[0][1], "x", 1) != 1)
            abort();
    }
    return NULL;
}

static void io_counts(unsigned long long *r, unsigned long long *w)
{
    char line[128];
    FILE *f = fopen("/proc/thread-self/io", "r");
    if (!f)
        abort();
    while (fgets(line, sizeof(line), f)) {
        sscanf(line, "syscr: %llu", r);
        sscanf(line, "syscw: %llu", w);
    }
    fclose(f);
}

int main(int argc, char **argv)
{
    pa_glib_mainloop *gm = NULL;
    pa_mainloop_api *api;
    pthread_t t;
    unsigned long long r0 = 0, w0 = 0, r1 = 0, w1 = 0;

    if (argc < 2)
        return 2;
    use_glib = strcmp(argv[1], "glib") == 0;
    use_defer = argc > 2 && strcmp(argv[2], "defer") == 0;
    if (use_glib) {
        gl = g_main_loop_new(NULL, FALSE);
        gm = pa_glib_mainloop_new(g_main_loop_get_context(gl));
        api = pa_glib_mainloop_get_api(gm);
    } else {
        pm = pa_mainloop_new();
        api = pa_mainloop_get_api(pm);
    }
    for (int i = 0; i < NFD; i++) {
        if (pipe(fds[i]))
            return 2;
        api->io_new(api, fds[i][0], PA_IO_EVENT_INPUT, io_cb, NULL);
    }
    defer = api->defer_new(api, defer_cb, NULL);
    api->defer_enable(defer, 0);

    io_counts(&r0, &w0);
    pthread_create(&t, NULL, writer, NULL);
    if (use_glib)
        g_main_loop_run(gl);
    else
        pa_mainloop_run(pm, NULL);
    io_counts(&r1, &w1);
    pthread_join(t, NULL);
    printf("%-6s %-8s events=%d main-thread read syscalls/event=%.2f write syscalls/event=%.2f\n",
           argv[1], use_defer ? "+defer" : "io-only", got,
           (double)(r1 - r0) / got, (double)(w1 - w0) / got);
    return 0;
}
