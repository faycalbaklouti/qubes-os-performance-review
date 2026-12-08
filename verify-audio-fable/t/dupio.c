/* Model (NOT pacat itself): two pa_io_events registered on the same blocking fd,
 * each callback doing a blocking read -- the situation pacat-simple-vchan is in
 * after pulseaudio_reconnect() (old play_stdio_event/rec_stdio_event are never
 * freed, new ones are created at READY; callback = libvchan_wait() = blocking
 * read on the evtchn fd).  One notification is sent.
 * glib adapter: one io event per dispatch, re-poll in between -> no hang.
 * pa_mainloop: dispatch_pollfds() runs every event with revents from the same
 * poll -> second callback blocks in read().  Usage: dupio glib|native */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <signal.h>
#include <stdint.h>
#include <sys/eventfd.h>
#include <glib.h>
#include <pulse/mainloop.h>
#include <pulse/glib-mainloop.h>
#include <pulse/timeval.h>

static int efd, calls, in_read;
static GMainLoop *gl; static pa_mainloop *pm; static int use_glib;

static void on_alarm(int s) { (void)s;
    char b[128]; int n = snprintf(b, sizeof b, "HANG: callback #%d blocked in read() (stale revents), calls=%d\n", calls, calls);
    if (in_read) { if (write(1, b, n)) {} _exit(3); }
    _exit(4);
}
static void io_cb(pa_mainloop_api *a, pa_io_event *e, int fd, pa_io_event_flags_t f, void *u) {
    uint64_t v; (void)a; (void)e; (void)f; (void)u;
    calls++; in_read = 1;
    if (read(fd, &v, sizeof v) != sizeof v) abort();   /* like libvchan_wait() */
    in_read = 0;
}
static void timer_cb(pa_mainloop_api *a, pa_time_event *e, const struct timeval *tv, void *u) {
    (void)a; (void)e; (void)tv; (void)u;
    printf("OK: loop still responsive after the notification, callbacks run=%d\n", calls);
    if (use_glib) g_main_loop_quit(gl); else pa_mainloop_quit(pm, 0);
}
int main(int argc, char **argv) {
    pa_mainloop_api *api; struct timeval tv; uint64_t one = 1;
    if (argc < 2) return 2;
    use_glib = !strcmp(argv[1], "glib");
    if (use_glib) { gl = g_main_loop_new(NULL, FALSE); api = pa_glib_mainloop_get_api(pa_glib_mainloop_new(g_main_loop_get_context(gl))); }
    else { pm = pa_mainloop_new(); api = pa_mainloop_get_api(pm); }
    efd = eventfd(0, 0);                 /* blocking, like /dev/xen/evtchn */
    api->io_new(api, efd, PA_IO_EVENT_INPUT, io_cb, NULL);   /* stale event from before the reconnect */
    api->io_new(api, efd, PA_IO_EVENT_INPUT, io_cb, NULL);   /* new event after the reconnect */
    pa_gettimeofday(&tv); pa_timeval_add(&tv, 500000);
    api->time_new(api, &tv, timer_cb, NULL);
    if (write(efd, &one, sizeof one) != sizeof one) abort(); /* one notification from the qube */
    signal(SIGALRM, on_alarm); alarm(3);
    if (use_glib) g_main_loop_run(gl); else pa_mainloop_run(pm, NULL);
    return 0;
}
