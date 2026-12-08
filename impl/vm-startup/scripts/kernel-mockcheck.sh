#!/bin/bash
# Syntax/type check of the three changed functions of a patched
# arch/x86/xen/time.c against stub declarations. NOT a kernel build.
set -eu
src=$1
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
{
cat <<'EOF'
#include <stdbool.h>
#include <stdio.h>
#define __init
#define pr_info printf
#define pr_info_once printf
#define static_call_update(name, func) ((void)(func))
#define __this_cpu_read(var) (var)
typedef unsigned long long u64;
struct timespec64;
struct x86_platform_ops {
	unsigned long (*calibrate_cpu)(void);
	unsigned long (*calibrate_tsc)(void);
	void (*get_wallclock)(struct timespec64 *ts);
	int (*set_wallclock)(const struct timespec64 *ts);
};
struct x86_init_timers { void (*timer_init)(void); void (*setup_percpu_clockev)(void); };
struct x86_init_ops { struct x86_init_timers timers; };
struct x86_cpuinit_ops { void (*setup_percpu_clockev)(void); };
static struct x86_platform_ops x86_platform;
static struct x86_init_ops x86_init;
static struct x86_cpuinit_ops x86_cpuinit;
static void *xen_vcpu;
static bool xen_have_vector_callback;
static u64 xen_sched_clock_offset;
#define XENFEAT_hvm_safe_pvclock 9
static int xen_feature(int f) { return f; }
static int xen_vcpu_nr(int cpu) { return cpu; }
static int xen_initial_domain(void) { return 0; }
static u64 xen_clocksource_read(void) { return 0; }
static u64 xen_steal_clock(int cpu) { return (u64)cpu; }
static u64 xen_sched_clock(void) { return 0; }
static void paravirt_set_sched_clock(u64 (*func)(void)) { (void)func; }
static unsigned long xen_tsc_khz(void) { return 1; }
static void xen_get_wallclock(struct timespec64 *ts) { (void)ts; }
static int xen_set_wallclock(const struct timespec64 *ts) { (void)ts; return 0; }
static void xen_time_init(void) { }
static void x86_init_noop(void) { }
static void xen_hvm_setup_cpu_clockevents(void) { }
EOF
sed -n "/^static void __init xen_init_time_common(/,/^}/p" "$src"
sed -n '/^void __init xen_init_time_ops(void)/,/^}/p' "$src"
sed -n '/^void __init xen_hvm_init_time_ops(void)/,/^}/p' "$src"
cat <<'EOF'
static unsigned long native_calibrate_cpu_early(void) { return 2; }

int main(int argc, char **argv)
{
	const char *mode = argc > 1 ? argv[1] : "pv";

	x86_platform.calibrate_cpu = native_calibrate_cpu_early;
	xen_have_vector_callback = true;
	if (mode[0] == 'p') {
		xen_init_time_ops();
	} else {
		if (mode[3] == '-')	/* hvm-delayed: boot vCPU >= 32 */
			xen_hvm_init_time_ops();
		xen_vcpu = &xen_sched_clock_offset;
		xen_hvm_init_time_ops();
	}
	printf("%s: calibrate_cpu %s\n", mode,
	       x86_platform.calibrate_cpu == xen_tsc_khz ? "xen_tsc_khz" :
	       "native_calibrate_cpu_early");
	return 0;
}
EOF
} > "$out/t.c"
sed -i 's/^void __init xen_init_time_ops/static void __init xen_init_time_ops/; s/^void __init xen_hvm_init_time_ops/static void __init xen_hvm_init_time_ops/' "$out/t.c"
gcc -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined -o "$out/t" "$out/t.c"
for mode in pv hvm hvm-delayed; do "$out/t" "$mode" | grep calibrate_cpu; done
