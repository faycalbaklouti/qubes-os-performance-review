/* Test stubs for running the REAL pacat-simple-vchan.c (unmodified upstream vs
 * the proposed pa_mainloop patch) without Xen: libvchan is backed by a blocking
 * eventfd (like /dev/xen/evtchn: read() blocks until an event is pending), the
 * vchans are always empty, QubesDB has no entries.  SIGUSR1 = "the qube sent one
 * notification on the playback vchan". */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <unistd.h>
#include <errno.h>
#include <signal.h>
#include <string.h>
#include <sys/eventfd.h>
#include <libvchan.h>
#include <qubesdb-client.h>

struct libvchan { int efd; int watch[2]; int connected; int port; };
static int play_efd = -1;
static void on_usr1(int s) { uint64_t one = 1; (void)s; if (play_efd >= 0 && write(play_efd, &one, sizeof one)) {} }

libvchan_t *libvchan_client_init_async(int domain, int port, EVTCHN *watch_fd) {
    struct libvchan *c = calloc(1, sizeof *c); (void)domain;
    c->efd = eventfd(0, EFD_CLOEXEC); c->port = port;
    if (pipe(c->watch) || write(c->watch[1], "x", 1) != 1) abort();
    *watch_fd = c->watch[0];
    if (port == 4713) { play_efd = c->efd; signal(SIGUSR1, on_usr1); }
    return c;
}
int libvchan_client_init_async_finish(libvchan_t *c, bool blocking) { char b; (void)blocking;
    if (read(c->watch[0], &b, 1) != 1)
        return -1;
    c->connected = 1;
    return 0;
}
int libvchan_wait(libvchan_t *c) { uint64_t v; static int n;
    int id = ++n; fprintf(stderr, "STUB libvchan_wait #%d enter (port %d)\n", id, c->port);
    while (read(c->efd, &v, sizeof v) < 0 && errno == EINTR) ;
    fprintf(stderr, "STUB libvchan_wait #%d return\n", id); return 0; }
int libvchan_is_open(libvchan_t *c) { return c->connected ? VCHAN_CONNECTED : VCHAN_WAITING; }
EVTCHN libvchan_fd_for_select(libvchan_t *c) { return c->efd; }
int libvchan_data_ready(libvchan_t *c) { (void)c; return 0; }
int libvchan_buffer_space(libvchan_t *c) { (void)c; return 65536; }
int libvchan_read(libvchan_t *c, void *d, size_t n) { (void)c; (void)d; (void)n; return 0; }
int libvchan_write(libvchan_t *c, const void *d, size_t n) { (void)c; (void)d; return (int)n; }
void libvchan_close(libvchan_t *c) { if (c->efd == play_efd) play_efd = -1; close(c->efd); close(c->watch[0]); close(c->watch[1]); free(c); }

struct qdb_handle { int p[2]; };
qdb_handle_t qdb_open(char *vm) { struct qdb_handle *h = calloc(1, sizeof *h); (void)vm; if (pipe(h->p)) abort(); return h; }
void qdb_close(qdb_handle_t h) { close(h->p[0]); close(h->p[1]); free(h); }
char *qdb_read(qdb_handle_t h, char *path, unsigned int *len) { (void)h; (void)path; (void)len; errno = ENOENT; return NULL; }
int qdb_write(qdb_handle_t h, char *path, char *v, unsigned int l) { (void)h; (void)path; (void)v; (void)l; return 1; }
int qdb_watch(qdb_handle_t h, char *path) { (void)h; (void)path; return 1; }
char *qdb_read_watch(qdb_handle_t h) { (void)h; return NULL; }
int qdb_watch_fd(qdb_handle_t h) { return h->p[0]; }
