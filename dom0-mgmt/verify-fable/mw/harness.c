/* verify-fable: count what the UNMODIFIED meminfo-writer.c parse()+send_to_qmemman() write over 50 polls
 * of an idle qube with constant memory use and NO swap in use. */
#include <stdio.h>
#include <string.h>
#define main mw_main
#include "meminfo-writer.c"
#undef main
static int n_mem, n_swap;
struct xs_handle *xs_domain_open(void) { return 0; }
bool xs_write(struct xs_handle *h, xs_transaction_t t, const char *path, const void *data, unsigned int len)
{ (void)h; (void)t; (void)data; (void)len; if (!strcmp(path, "memory/meminfo")) n_mem++; else if (!strcmp(path, "memory/swapinfo")) n_swap++; return true; }
int main(int argc, char **argv)
{
    const char *swapfree = argc > 1 ? argv[1] : "1048572";
    char buf[512];
    snprintf(buf, sizeof buf, "MemTotal:        4000000 kB\nMemFree:         2000000 kB\nMemAvailable:    3000000 kB\nBuffers:           10000 kB\nCached:           500000 kB\nSwapCached:            0 kB\nSwapTotal:       1048572 kB\nSwapFree:        %s kB\n", swapfree);
    used_mem_change_threshold = 30000; used_swap_change_threshold = 30000;
    for (int i = 0; i < 50; i++) { UsedMem *u = parse(buf, "4000000"); send_to_qmemman(0, u); free(u); }
    printf("SwapFree=%s kB: 50 polls -> memory/meminfo writes: %d, memory/swapinfo writes: %d\n", swapfree, n_mem, n_swap);
    return 0;
}
