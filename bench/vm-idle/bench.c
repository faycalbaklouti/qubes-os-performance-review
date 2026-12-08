/* Per-tick cost of meminfo-writer: exact upstream parse() + the same preads. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/sysinfo.h>
#include "parse_orig.inc"

static double now_ns(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec * 1e9 + ts.tv_nsec;
}

static void pread0(int fd, char *buf, size_t n)
{
	ssize_t r = pread(fd, buf, n - 1, 0);
	if (r < 0) { perror("pread"); exit(1); }
	buf[r] = 0;
}

int main(int argc, char **argv)
{
	int iters = argc > 1 ? atoi(argv[1]) : 20000;
	int mfd = open("/proc/meminfo", O_RDONLY);
	int cfd = open("/sys/devices/system/xen_memory/xen_memory0/info/current_kb", O_RDONLY);
	char mbuf[4096], cbuf[32], cbuf2[32];
	volatile long sink = 0;
	double t0, t1;
	used_mem_change_threshold = 30000;
	used_swap_change_threshold = 30000;
	if (mfd < 0) { perror("meminfo"); return 1; }
	if (cfd < 0) /* not a Xen guest: use a constant */
		strcpy(cbuf, "0");
	t0 = now_ns();
	for (int i = 0; i < iters; i++) { pread0(mfd, mbuf, sizeof(mbuf)); sink += mbuf[0]; }
	t1 = now_ns();
	printf("pread(/proc/meminfo, %zu bytes): %8.2f us\n", strlen(mbuf), (t1 - t0) / iters / 1e3);
	if (cfd >= 0) {
		t0 = now_ns();
		for (int i = 0; i < iters; i++) { pread0(cfd, cbuf, sizeof(cbuf)); sink += cbuf[0]; }
		t1 = now_ns();
		printf("pread(current_kb):              %8.2f us\n", (t1 - t0) / iters / 1e3);
	}
	t0 = now_ns();
	for (int i = 0; i < iters; i++) { UsedMem *u = parse(mbuf, cbuf); sink += (long)u->mem; free(u); }
	t1 = now_ns();
	printf("upstream parse() incl. malloc:  %8.2f us\n", (t1 - t0) / iters / 1e3);
	t0 = now_ns();
	for (int i = 0; i < iters; i++) {
		if (cfd >= 0) pread0(cfd, cbuf, sizeof(cbuf));
		pread0(mfd, mbuf, sizeof(mbuf));
		if (cfd >= 0) pread0(cfd, cbuf2, sizeof(cbuf2));
		UsedMem *u = parse(mbuf, cbuf); sink += (long)u->mem; free(u);
	}
	t1 = now_ns();
	printf("full update() minus xenstore:   %8.2f us\n", (t1 - t0) / iters / 1e3);
	struct sysinfo si;
	t0 = now_ns();
	for (int i = 0; i < iters; i++) { sysinfo(&si); sink += si.freeram; }
	t1 = now_ns();
	printf("sysinfo() (reference):          %8.2f us\n", (t1 - t0) / iters / 1e3);
	return (int)(sink & 0);
}
