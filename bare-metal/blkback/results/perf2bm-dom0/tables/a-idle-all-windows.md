# A/B results: tmp.VWyrTeqfIF

Arms are kit builds of the same source tree: `stock` (no patch), `p1` (patch 1/2 only), `patched` (series v3); `distro` is the signed Qubes module. Wake-ups are voluntary + involuntary context switches of each ring thread per second.

## (a) idle wake-ups and C-states

| arm (label) | module | kernel | status | rings | windows x s | mean wakeups/s per ring | median | p95 | max | all rings wakeups/s | dom0 ctxt/s | C0 % | C1 % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| stock-1 | stock | 6.18.64-1.qubes.fc41.x86_64 | DONE | 80 | 5 x 60 | 10.889 | 9.614 | 10.037 | 39.424 | 871.1 | 2367 | 4.34 | 88.12 |
| patched-2 | patched | 6.18.64-1.qubes.fc41.x86_64 | DONE | 80 | 5 x 60 | 0.999 | 0.000 | 0.400 | 30.296 | 79.9 | 876 | 2.88 | 85.06 |
| stock-3 | stock | 6.18.64-1.qubes.fc41.x86_64 | DONE | 80 | 5 x 60 | 10.511 | 9.615 | 9.782 | 39.477 | 840.9 | 2215 | 4.25 | 88.25 |
| patched-4 | patched | 6.18.64-1.qubes.fc41.x86_64 | DONE | 80 | 5 x 60 | 0.997 | 0.000 | 0.399 | 30.027 | 79.7 | 856 | 2.78 | 84.33 |

C-state columns: share of time in each state over the window (xenpm get-cpuidle-states deltas), mean over the physical CPUs, only for states every CPU has; states only some CPUs have are reported per CPU 0 in the table below. PC/CC columns: package/core residency of the first CPU's package as % of wall time (absent when Xen reports none).

Per module variant, all windows of all runs: mean (min-max over windows).

| metric | patched (2 runs, 10 windows, rings 80) | stock (2 runs, 10 windows, rings 80) |
|---|---|---|
| wake-ups/s per ring | 0.998 (0.006-3.372) | 10.700 (9.615-12.957) |
| all rings, wake-ups/s | 80 (0-270) | 856 (769-1037) |
| % of rings with 0 wake-ups in the window | 84.00 (75.00-93.75) | 0.00 (0.00-0.00) |
| busiest ring, wake-ups/s | 12.186 (0.100-30.296) | 21.588 (9.629-39.477) |
| wake-ups/s per ring, 1-vCPU qubes | 1.243 (0.007-4.202) | 10.916 (9.615-13.791) |
| wake-ups/s per ring, 4-vCPU qubes | 0.019 (0.000-0.055) | 9.838 (9.614-11.813) |
| dom0 context switches/s | 866 (522-1666) | 2291 (1865-3043) |
| physical CPU idle entries/s, all CPUs (xenpm transitions) | 1982 (1504-2998) | 3309 (2737-4218) |
| C0 share of CPU time (mean over CPUs), % | 2.83 (2.35-3.88) | 4.30 (3.76-5.27) |
| C1 share of CPU time (mean over CPUs), % | 84.70 (83.86-85.52) | 88.18 (87.67-88.47) |
| CPU 0 C0 share of time, % | 2.73 (1.92-4.40) | 4.27 (3.22-5.57) |
| CPU 0 C1 share of time, % | 22.44 (16.19-27.51) | 50.61 (46.71-55.91) |
| CPU 0 C2 share of time, % | 46.57 (43.08-51.12) | 39.99 (31.97-46.58) |
| CPU 0 C3 share of time, % | 28.25 (21.46-37.26) | 5.13 (0.98-11.35) |

Per disk and qube size: wake-ups/s per ring, mean over rings and windows (min-max over ring-windows), and ring-windows with 0 wake-ups.

| qube vCPUs | disk | patched | stock |
|---|---|---|---|
| 1 | xvda | 4.970 (0.000-30.296), 51/160 zero | 14.815 (9.599-39.477), 0/160 zero |
| 1 | xvdb | 0.000 (0.000-0.000), 160/160 zero | 9.616 (9.611-9.631), 0/160 zero |
| 1 | xvdc | 0.000 (0.000-0.000), 160/160 zero | 9.616 (9.611-9.647), 0/160 zero |
| 1 | xvdd | 0.000 (0.000-0.000), 160/160 zero | 9.616 (9.611-9.648), 0/160 zero |
| 4 | xvda | 0.075 (0.000-0.316), 21/40 zero | 10.502 (9.611-26.161), 0/40 zero |
| 4 | xvdb | 0.000 (0.000-0.000), 40/40 zero | 9.616 (9.611-9.632), 0/40 zero |
| 4 | xvdc | 0.000 (0.000-0.000), 40/40 zero | 9.615 (9.611-9.631), 0/40 zero |
| 4 | xvdd | 0.000 (0.000-0.000), 40/40 zero | 9.617 (9.611-9.632), 0/40 zero |

Interrupts and IPIs per second (dom0 /proc/interrupts):

| line | stock-1 | patched-2 | stock-3 | patched-4 |
|---|---|---|---|---|
| 120 xen-percpu -virq timer0 | 202.4 | 83.7 | 199.4 | 85.7 |
| 121 xen-percpu -ipi spinlock0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 122 xen-percpu -ipi resched0 | 1.7 | 1.7 | 1.7 | 1.7 |
| 123 xen-percpu -ipi callfunc0 | 0.1 | 0.1 | 0.1 | 0.1 |
| 124 xen-percpu -ipi callfuncsingle0 | 156.7 | 62.4 | 151.3 | 75.6 |
| 125 xen-percpu -ipi irqwork0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 126 xen-percpu -virq timer1 | 188.6 | 79.6 | 194.9 | 76.5 |
| 127 xen-percpu -ipi resched1 | 1.3 | 1.3 | 1.2 | 1.1 |
| 128 xen-percpu -ipi callfunc1 | 0.1 | 0.1 | 0.1 | 0.1 |
| 129 xen-percpu -ipi callfuncsingle1 | 150.1 | 47.1 | 119.4 | 60.2 |
| 130 xen-percpu -ipi irqwork1 | 0.0 | 0.0 | 0.0 | 0.0 |
| 131 xen-percpu -virq timer2 | 194.3 | 80.9 | 201.7 | 82.8 |
| 132 xen-percpu -ipi resched2 | 1.5 | 1.4 | 1.5 | 1.5 |
| 133 xen-percpu -ipi callfunc2 | 0.1 | 0.1 | 0.1 | 0.1 |
| 134 xen-percpu -ipi callfuncsingle2 | 142.1 | 55.3 | 140.2 | 54.4 |
| 135 xen-percpu -ipi irqwork2 | 0.0 | 0.0 | 0.0 | 0.0 |
| 136 xen-percpu -virq timer3 | 193.3 | 73.5 | 192.3 | 80.8 |
| 137 xen-percpu -ipi resched3 | 1.3 | 1.2 | 1.3 | 1.1 |
| 138 xen-percpu -ipi callfunc3 | 0.1 | 0.1 | 0.1 | 0.1 |
| 139 xen-percpu -ipi callfuncsingle3 | 138.1 | 51.4 | 128.1 | 32.0 |
| 140 xen-percpu -ipi irqwork3 | 0.0 | 0.0 | 0.0 | 0.0 |
| 141 xen-percpu -virq timer4 | 198.3 | 84.2 | 190.3 | 76.8 |
| 142 xen-percpu -ipi resched4 | 1.6 | 1.7 | 1.5 | 1.4 |
| 143 xen-percpu -ipi callfunc4 | 0.1 | 0.1 | 0.1 | 0.1 |
| 144 xen-percpu -ipi callfuncsingle4 | 143.4 | 56.2 | 134.5 | 53.2 |
| 145 xen-percpu -ipi irqwork4 | 0.0 | 0.0 | 0.0 | 0.0 |
| 146 xen-percpu -virq timer5 | 198.4 | 87.6 | 178.7 | 76.9 |
| 147 xen-percpu -ipi resched5 | 1.2 | 1.2 | 1.4 | 1.2 |
| 148 xen-percpu -ipi callfunc5 | 0.1 | 0.1 | 0.1 | 0.1 |
| 149 xen-percpu -ipi callfuncsingle5 | 128.7 | 51.4 | 119.4 | 51.8 |
| 150 xen-percpu -ipi irqwork5 | 0.0 | 0.0 | 0.0 | 0.0 |
| 151 xen-percpu -ipi spinlock1 | 0.0 | 0.0 | 0.0 | 0.0 |
| 152 xen-percpu -ipi spinlock2 | 0.0 | 0.0 | 0.0 | 0.0 |
| 153 xen-percpu -ipi spinlock3 | 0.0 | 0.0 | 0.0 | 0.0 |
| 154 xen-percpu -ipi spinlock4 | 0.0 | 0.0 | 0.0 | 0.0 |
| 155 xen-percpu -ipi spinlock5 | 0.0 | 0.0 | 0.0 | 0.0 |
| CAL Function call interrupts | 859.7 | 324.5 | 793.6 | 327.9 |
| LOC Local timer interrupts | 0.0 | 0.0 | 0.0 | 0.0 |
| RES Rescheduling interrupts | 8.6 | 8.5 | 8.5 | 8.1 |
| THR Threshold APIC interrupts | 0.0 | 0.0 | 0.0 | 0.0 |

