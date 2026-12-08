/*
 * Deterministic simulation harness for qmemman/meminfo-writer.c.
 * The writer source is compiled unmodified; only its I/O, clock, fork and
 * xenstore calls are redirected to the simulation below (virtual time).
 * Usage: sim SCENARIO [burst_offset_ms]
 * Exit status = number of failed assertions for that scenario.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define open sim_open
#define pread sim_pread
#define usleep sim_usleep
#define fork sim_fork
#define xs_domain_open sim_xs_domain_open
#define xs_write sim_xs_write
#define syslog sim_syslog
#define main mw_main
#include MW_SOURCE
#undef main

#define MAXREC 200000
static long long now_us;
static long long end_us;
static const char *scenario;
static long long burst_start_us;
static long long poll_t[MAXREC];
static int npoll;
struct wr { long long t; char key[32]; long long val; };
static struct wr wr[MAXREC];
static int nwr;
static int failures;

#define KB_MB 1024LL
#define MAXTR 20000
static int ntr, tri;
static long long tr[MAXTR][8]; /* t_us MemTotal MemFree Buffers Cached SwapTotal SwapFree current_kb */
static void load_trace(const char *p)
{
	FILE *f = fopen(p, "r");
	if (!f) { perror(p); exit(2); }
	while (ntr < MAXTR && fscanf(f, "%lld %lld %lld %lld %lld %lld %lld %lld", &tr[ntr][0], &tr[ntr][1],
		&tr[ntr][2], &tr[ntr][3], &tr[ntr][4], &tr[ntr][5], &tr[ntr][6], &tr[ntr][7]) == 8)
		ntr++;
	fclose(f);
}
static long long tr_used(int i) { return tr[i][7] - tr[i][3] - tr[i][4] - tr[i][2] + tr[i][5] - tr[i][6]; }
static long long noise(long long t)
{
	unsigned long long b = (unsigned long long)(t / 100000) * 2654435761ULL;
	return (long long)((b >> 7) % 801) - 400; /* +-400 kB */
}

/* writer-visible state at time t: used (incl. swap), current_kb, swap used */
static void state(long long t, long long *used, long long *cur, long long *swp)
{
	*cur = 1000 * KB_MB;
	*swp = 0;
	*used = 300 * KB_MB + noise(t);
	if (!strcmp(scenario, "idle-large")) {
		*cur = 1500 * KB_MB; /* 1.2 GB headroom, typical idle qube with spare memory */
	} else if (!strcmp(scenario, "nearfull")) {
		*used = 790 * KB_MB + noise(t);
	} else if (!strcmp(scenario, "burst") || !strcmp(scenario, "burst-tight")) {
		long long dt = t - burst_start_us;
		if (!strcmp(scenario, "burst-tight")) {
			*cur = 1350 * KB_MB; /* used/current = 0.74: just below "nearly full" */
			*used += 700 * KB_MB;
		}
		if (dt > 0)
			*used += (dt >= 1000000 ? 600 * KB_MB : 600 * KB_MB * dt / 1000000);
	} else if (!strcmp(scenario, "drift")) {
		if (t > 20000000) {
			long long dt = t - 20000000;
			if (dt > 60000000)
				dt = 60000000;
			*used += 2 * KB_MB * dt / 1000000; /* 2 MB/s for 60 s */
		}
	} else if (!strcmp(scenario, "swap")) {
		if (t > 20000000 && t <= 60000000)
			*swp = 50 * KB_MB;
	} else if (!strcmp(scenario, "balloon")) {
		if (t > 20000000) {
			long long dt = t - 20000000;
			if (dt > 2000000)
				dt = 2000000;
			*cur -= 300 * KB_MB * dt / 2000000;
		}
	}
}

int sim_open(const char *path, int flags, ...)
{
	(void)flags;
	if (!strcmp(path, "/proc/meminfo"))
		return 100;
	if (!strcmp(path, "/sys/devices/system/xen_memory/xen_memory0/info/current_kb"))
		return 101;
	return -1;
}

ssize_t sim_pread(int fd, void *buf, size_t n, off_t off)
{
	long long used, cur, swp, buffers = 20 * KB_MB, cached, memfree;
	long long swaptotal = 1048572;
	char tmp[4096];
	int len;
	(void)off;
	if (ntr) {
		while (tri + 1 < ntr && tr[tri + 1][0] <= now_us)
			tri++;
		if (fd == 101)
			len = snprintf(tmp, sizeof(tmp), "%lld\n", tr[tri][7]);
		else
			len = snprintf(tmp, sizeof(tmp),
			"MemTotal:        %8lld kB\nMemFree:         %8lld kB\n"
			"MemAvailable:    %8lld kB\nBuffers:         %8lld kB\n"
			"Cached:          %8lld kB\nSwapCached:             0 kB\n"
			"Active:            100000 kB\nInactive:          100000 kB\n"
			"Active(anon):       50000 kB\nInactive(anon):     50000 kB\n"
			"Active(file):       50000 kB\nInactive(file):     50000 kB\n"
			"Unevictable:            0 kB\nMlocked:                0 kB\n"
			"SwapTotal:       %8lld kB\nSwapFree:        %8lld kB\n"
			"Zswap:                  0 kB\nZswapped:               0 kB\n",
			tr[tri][1], tr[tri][2], tr[tri][2], tr[tri][3], tr[tri][4], tr[tri][5], tr[tri][6]);
		if ((size_t)len > n) len = (int)n;
		memcpy(buf, tmp, len);
		return len;
	}
	state(now_us, &used, &cur, &swp);
	if (fd == 101) {
		len = snprintf(tmp, sizeof(tmp), "%lld\n", cur);
	} else {
		cached = cur - buffers - (used - swp) - 20 * KB_MB;
		if (cached > 400 * KB_MB)
			cached = 400 * KB_MB;
		memfree = cur - buffers - cached - (used - swp);
		len = snprintf(tmp, sizeof(tmp),
			"MemTotal:        %8lld kB\nMemFree:         %8lld kB\n"
			"MemAvailable:    %8lld kB\nBuffers:         %8lld kB\n"
			"Cached:          %8lld kB\nSwapCached:             0 kB\n"
			"Active:            100000 kB\nInactive:          100000 kB\n"
			"Active(anon):       50000 kB\nInactive(anon):     50000 kB\n"
			"Active(file):       50000 kB\nInactive(file):     50000 kB\n"
			"Unevictable:            0 kB\nMlocked:                0 kB\n"
			"SwapTotal:       %8lld kB\nSwapFree:        %8lld kB\n"
			"Zswap:                  0 kB\nZswapped:               0 kB\n"
			"Dirty:                  0 kB\nWriteback:              0 kB\n",
			cur + 400 * KB_MB, memfree, memfree + cached, buffers, cached,
			swaptotal, swaptotal - swp);
	}
	if ((size_t)len > n)
		len = (int)n;
	memcpy(buf, tmp, len);
	return len;
}

pid_t sim_fork(void) { return 0; }
struct xs_handle *sim_xs_domain_open(void) { static char h; return (struct xs_handle *)&h; }
void sim_syslog(int prio, const char *fmt, ...) { (void)prio; (void)fmt; }

bool sim_xs_write(struct xs_handle *h, xs_transaction_t t, const char *path,
		  const void *data, unsigned int len)
{
	char v[64];
	(void)h; (void)t;
	if (nwr >= MAXREC || len >= sizeof(v))
		abort();
	memcpy(v, data, len);
	v[len] = 0;
	for (unsigned i = 0; i < len; i++)
		if (v[i] < 0x30 || v[i] > 0x39)
			abort(); /* protocol: decimal ASCII only */
	wr[nwr].t = now_us;
	snprintf(wr[nwr].key, sizeof(wr[nwr].key), "%s", path);
	wr[nwr].val = atoll(v);
	nwr++;
	return true;
}

static void check(int ok, const char *what)
{
	printf("  %-4s %s\n", ok ? "ok" : "FAIL", what);
	if (!ok)
		failures++;
}

static double polls_per_s(long long a, long long b)
{
	int c = 0;
	for (int i = 0; i < npoll; i++)
		if (poll_t[i] >= a && poll_t[i] < b)
			c++;
	return c * 1e6 / (double)(b - a);
}

static int nwrites(const char *key, long long a, long long b)
{
	int c = 0;
	for (int i = 0; i < nwr; i++)
		if (!strcmp(wr[i].key, key) && wr[i].t >= a && wr[i].t < b)
			c++;
	return c;
}

static long long first_write_after(const char *key, long long a)
{
	for (int i = 0; i < nwr; i++)
		if (!strcmp(wr[i].key, key) && wr[i].t >= a)
			return wr[i].t;
	return -1;
}

static long long last_value(const char *key)
{
	for (int i = nwr - 1; i >= 0; i--)
		if (!strcmp(wr[i].key, key))
			return wr[i].val;
	return -1;
}

static void finish(void)
{
	long long used, cur, swp;
	char msg[256];
	if (ntr) {
		long long over30 = 0, over60 = 0, over100 = 0, maxerr = 0, rep = -1, nearfull = 0;
		int w = 0, nm = 0;
		for (int i = 0; i + 1 < ntr && tr[i][0] < end_us; i++) {
			long long dt = tr[i + 1][0] - tr[i][0], e;
			while (w < nwr && wr[w].t <= tr[i][0]) { if (!strcmp(wr[w].key, "memory/meminfo")) { rep = wr[w].val; nm++; } w++; }
			if (rep < 0) continue;
			e = llabs(tr_used(i) - rep);
			if (e > maxerr) maxerr = e;
			if (e > 30000) over30 += dt;
			if (e > 60000) over60 += dt;
			if (e > 100000) over100 += dt;
			if (tr_used(i) / 10 > (tr[i][7] + 12) / 13) nearfull += dt;
		}
		if (getenv("BT")) { long long bt = atoll(getenv("BT")), bv = atoll(getenv("BV")); long long ft = -1;
		  for (int i = 0; i < nwr; i++) if (!strcmp(wr[i].key, "memory/meminfo") && wr[i].t >= bt && wr[i].val > bv) { ft = wr[i].t; break; }
		  printf("detect_ms=%lld\n", ft < 0 ? -1 : (ft - bt) / 1000); exit(0); }
		{ long long sum = 0, prev = -1; int big = 0; long long gaps[5] = {0};
		  for (int i = 0; i < nwr; i++) if (!strcmp(wr[i].key, "memory/meminfo")) { if (prev >= 0) { sum += llabs(wr[i].val - prev); if (llabs(wr[i].val - prev) > 60000) big++; } prev = wr[i].val; }
		  for (int i = 0; i + 1 < npoll; i++) { long long g = poll_t[i + 1] - poll_t[i]; gaps[g <= 100000 ? 0 : g <= 200000 ? 1 : g <= 400000 ? 2 : g <= 800000 ? 3 : 4] += g; }
		  printf("  sum |delta reported| = %lld MB, reports with |delta| > 60 MB: %d; time spent at interval 100ms/200/400/800/>800: %.0f/%.0f/%.0f/%.0f/%.0f s\n", sum / 1024, big, gaps[0] / 1e6, gaps[1] / 1e6, gaps[2] / 1e6, gaps[3] / 1e6, gaps[4] / 1e6); }
		printf("trace: %.0f s, samples=%d (%.2f/s), meminfo_writes=%d, swapinfo_writes=%d\n", end_us / 1e6, npoll,
		       npoll * 1e6 / end_us, nwrites("memory/meminfo", 0, end_us), nwrites("memory/swapinfo", 0, end_us));
		printf("  dom0 view stale by >30MB: %.2f s, >60MB: %.2f s, >100MB: %.2f s; max staleness %lld kB; time in nearly-full range %.1f s\n",
		       over30 / 1e6, over60 / 1e6, over100 / 1e6, maxerr, nearfull / 1e6);
		exit(0);
	}
	state(end_us, &used, &cur, &swp);
	printf("%s: polls=%d meminfo_writes=%d swapinfo_writes=%d idle_polls_per_s=%.2f\n",
	       scenario, npoll, nwrites("memory/meminfo", 0, end_us),
	       nwrites("memory/swapinfo", 0, end_us), polls_per_s(10000000, 20000000));
	/* protocol / behaviour checks (must hold before and after the change) */
	check(last_value("memory/meminfo") >= 0 &&
	      llabs(last_value("memory/meminfo") - used) <= 30000,
	      "last reported meminfo within threshold of actual usage");
	if (!strcmp(scenario, "idle") || !strcmp(scenario, "idle-large")) {
		check(nwrites("memory/meminfo", 0, end_us) == 1, "idle: exactly one meminfo report");
		snprintf(msg, sizeof(msg), "idle: swapinfo reports <= 1 (got %d)",
			 nwrites("memory/swapinfo", 0, end_us));
		check(nwrites("memory/swapinfo", 0, end_us) <= 1, msg);
		snprintf(msg, sizeof(msg), "idle: <= 2 samples/s while stable (got %.2f)",
			 polls_per_s(10000000, end_us));
		check(polls_per_s(10000000, end_us) <= 2.0, msg);
	} else if (!strcmp(scenario, "burst") || !strcmp(scenario, "burst-tight")) {
		long long t = first_write_after("memory/meminfo", burst_start_us);
		printf("burst_latency_ms=%.1f\n", t < 0 ? -1.0 : (t - burst_start_us) / 1000.0);
		check(t >= 0 && t - burst_start_us <= 1100000, "burst: reported within 1.1 s");
	} else if (!strcmp(scenario, "nearfull")) {
		snprintf(msg, sizeof(msg), "nearfull: still >= 9 samples/s (got %.2f)",
			 polls_per_s(10000000, end_us));
		check(polls_per_s(10000000, end_us) >= 9.0, msg);
	} else if (!strcmp(scenario, "drift")) {
		int n = nwrites("memory/meminfo", 20000000, end_us);
		snprintf(msg, sizeof(msg), "drift: 3..5 reports for +120 MB (got %d)", n);
		check(n >= 3 && n <= 5, msg);
	} else if (!strcmp(scenario, "swap")) {
		int n = nwrites("memory/swapinfo", 0, end_us);
		snprintf(msg, sizeof(msg), "swap: 3 swapinfo reports (0, 50 MB, 0) (got %d)", n);
		check(n == 3, msg);
		check(last_value("memory/swapinfo") == 0, "swap: last swapinfo is 0");
	} else if (!strcmp(scenario, "balloon")) {
		check(nwrites("memory/meminfo", 0, end_us) == 1, "balloon: no extra meminfo report");
	}
	exit(failures);
}

int sim_usleep(useconds_t us)
{
	if (npoll >= MAXREC)
		abort();
	poll_t[npoll++] = now_us;
	now_us += us;
	if (now_us >= end_us)
		finish();
	return 0;
}

int main(int argc, char **argv)
{
	char *mw_argv[] = { "meminfo-writer", "30000", "100000", NULL };
	if (argc < 2)
		return 2;
	scenario = argv[1];
	end_us = 120000000;
	if (!strcmp(scenario, "trace")) { load_trace(argv[2]); end_us = tr[ntr - 1][0]; if (argc > 3) now_us = atoll(argv[3]) * 1000; argc = 2; }
	burst_start_us = 30000000 + (argc > 2 ? atoll(argv[2]) * 1000 : 50000);
	return mw_main(3, mw_argv);
}
