import sys

path = sys.argv[1]
s = open(path).read()


def sub(old, new):
    global s
    assert s.count(old) == 1, (old, s.count(old))
    s = s.replace(old, new)


sub('''static void __init xen_init_time_common(void)
{''', '''static void __init xen_init_time_common(bool early)
{''')

sub('''	x86_platform.calibrate_tsc = xen_tsc_khz;
	x86_platform.get_wallclock = xen_get_wallclock;
}
''', '''	x86_platform.calibrate_tsc = xen_tsc_khz;
	/*
	 * Native CPU frequency calibration falls back to the PIT, which PVH
	 * and PV domU guests do not have: each of its ~100000 port reads traps
	 * into Xen before it gives up. Replace it only before the early TSC
	 * calibration, the late one in tsc_init() expects the native hook.
	 */
	if (early)
		x86_platform.calibrate_cpu = xen_tsc_khz;
	x86_platform.get_wallclock = xen_get_wallclock;
}
''')

sub('''void __init xen_init_time_ops(void)
{
	xen_init_time_common();
''', '''void __init xen_init_time_ops(void)
{
	xen_init_time_common(true);
''')

sub('''	static bool hvm_time_initialized;
''', '''	static bool hvm_time_initialized;
	static bool hvm_time_delayed;
''')

sub('''			xen_vcpu_nr(0));
		return;
	}

	xen_init_time_common();
''', '''			xen_vcpu_nr(0));
		hvm_time_delayed = true;
		return;
	}

	xen_init_time_common(!hvm_time_delayed);
''')

open(path, 'w').write(s)
