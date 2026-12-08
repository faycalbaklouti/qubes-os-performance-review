/* Model only (NOT pacat, NOT Xen): dispatch fairness of libpulse GLib adapter vs
 * pa_mainloop.  fd A (registered last = head of the io list, like pacat play
 * vchan event) is kept readable by a flooding thread; fd B (registered first,
 * like the QubesDB mic-control watch) gets ONE byte after 0.5 s.  Reports how
 * long B waits before its callback runs.  Usage: starve glib|native */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <pthread.h>
#include <time.h>
#include <sys/eventfd.h>
#include <glib.h>
#include <pulse/mainloop.h>
#include <pulse/glib-mainloop.h>
#include <pulse/timeval.h>

static int efd, bp[2], use_glib; static volatile int stop; static unsigned long na; static double t_b_sent, t_b_seen = -1;
static GMainLoop *gl; static pa_mainloop *pm;
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static void a_cb(pa_mainloop_api *a, pa_io_event *e, int fd, pa_io_event_flags_t f, void *u) {
    uint64_t v; (void)a; (void)e; (void)f; (void)u; if (read(fd, &v, sizeof v) == sizeof v) na++; }
static void b_cb(pa_mainloop_api *a, pa_io_event *e, int fd, pa_io_event_flags_t f, void *u) {
    char c; (void)a; (void)e; (void)f; (void)u; if (read(fd, &c, 1) == 1) t_b_seen = now(); }
static void end_cb(pa_mainloop_api *a, pa_time_event *e, const struct timeval *tv, void *u) {
    (void)a; (void)e; (void)tv; (void)u; stop = 1;
    if (t_b_seen < 0) printf("%-6s: A callbacks=%lu; B callback NOT run in %.1f s while A was flooded (starved)\n", use_glib ? "glib" : "native", na, now() - t_b_sent);
    else printf("%-6s: A callbacks=%lu; B callback ran %.6f s after its event\n", use_glib ? "glib" : "native", na, t_b_seen - t_b_sent);
    if (use_glib) g_main_loop_quit(gl); else pa_mainloop_quit(pm, 0);
}
static void *flood(void *x) { uint64_t one = 1; (void)x; while (!stop) if (write(efd, &one, sizeof one) < 0) break; return NULL; }
static void *sendb(void *x) { (void)x; usleep(500000); t_b_sent = now(); if (write(bp[1], "x", 1) != 1) abort(); return NULL; }
int main(int argc, char **argv) {
    pa_mainloop_api *api; struct timeval tv; pthread_t t1, t2;
    if (argc < 2) return 2;
    use_glib = !strcmp(argv[1], "glib");
    if (use_glib) { gl = g_main_loop_new(NULL, FALSE); api = pa_glib_mainloop_get_api(pa_glib_mainloop_new(g_main_context_default())); }
    else { pm = pa_mainloop_new(); api = pa_mainloop_get_api(pm); }
    efd = eventfd(0, 0); if (pipe(bp)) return 2;
    api->io_new(api, bp[0], PA_IO_EVENT_INPUT, b_cb, NULL);
    api->io_new(api, efd, PA_IO_EVENT_INPUT, a_cb, NULL);
    pa_gettimeofday(&tv); pa_timeval_add(&tv, 3500000); api->time_new(api, &tv, end_cb, NULL);
    pthread_create(&t1, NULL, flood, NULL); pthread_create(&t2, NULL, sendb, NULL);
    if (use_glib) g_main_loop_run(gl); else pa_mainloop_run(pm, NULL);
    return 0;
}
