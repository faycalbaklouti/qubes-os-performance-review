/* Corner case: agent side closed while the dom0->agent ring is full and dom0 still has queued data.
 * Stock write_data() returns (the caller then reaches poll() and runs vchan_at_eof = restart_guid);
 * what does the patched one do? */
#include <stdio.h>
#include <stdlib.h>
#include <libvchan.h>
#include <double-buffer.h>
#include "txrx.h"
struct libvchan { int x; };
static int is_open = 1, space = 0;
int libvchan_buffer_space(libvchan_t *c) { (void)c; return space; }
int libvchan_write(libvchan_t *c, const void *d, size_t s) { (void)c; (void)d; if (!is_open) return -1; if ((int)s > space) s = space; space -= s; return s; }
void libvchan_set_blocking(libvchan_t *c, bool b) { (void)c; (void)b; }
int libvchan_read(libvchan_t *c, void *d, size_t s) { (void)c; (void)d; (void)s; return -1; }
int libvchan_data_ready(libvchan_t *c) { (void)c; return 0; }
int libvchan_is_open(libvchan_t *c) { (void)c; return is_open; }
int libvchan_fd_for_select(libvchan_t *c) { (void)c; return -1; }
int libvchan_wait(libvchan_t *c) { (void)c; return 0; }
void libvchan_close(libvchan_t *c) { (void)c; }
static void at_exit(void) { printf("-> process EXITED inside write_data() (vchan_at_eof/restart_guid not reached)\n"); fflush(stdout); }
int main(void) {
    struct libvchan v; char m[28] = { 0 };
    double_buffer_init(); atexit(at_exit);
    write_data(&v, m, sizeof m);            /* ring full: stays queued */
    is_open = 0;                            /* agent closes its end */
    write_data(&v, NULL, 0);                /* what wait_for_vchan_or_argfd_once() does first */
    printf("-> write_data() returned; poll() path would call vchan_at_eof (restart_guid)\n"); fflush(stdout);
    _Exit(0);
}
