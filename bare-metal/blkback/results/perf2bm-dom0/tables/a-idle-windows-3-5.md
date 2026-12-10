# A/B results: tmp.VWyrTeqfIF

Arms are kit builds of the same source tree: `stock` (no patch), `p1` (patch 1/2 only), `patched` (series v3); `distro` is the signed Qubes module. Wake-ups are voluntary + involuntary context switches of each ring thread per second.

## (a) idle wake-ups and C-states

Only windows 3 and later of each run are used.

| arm (label) | module | kernel | status | rings | windows x s | mean wakeups/s per ring | median | p95 | max | all rings wakeups/s | dom0 ctxt/s | C0 % | C1 % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| stock-1 | stock | 6.18.64-1.qubes.fc41.x86_64 | DONE | 80 | 3 x 60 | 9.621 | 9.614 | 9.631 | 9.980 | 769.7 | 1962 | 3.93 | 88.36 |
| patched-2 | patched | 6.18.64-1.qubes.fc41.x86_64 | DONE | 80 | 3 x 60 | 0.020 | 0.000 | 0.104 | 0.399 | 1.6 | 554 | 2.53 | 85.04 |
| stock-3 | stock | 6.18.64-1.qubes.fc41.x86_64 | DONE | 80 | 3 x 60 | 9.620 | 9.615 | 9.632 | 9.798 | 769.6 | 1913 | 3.93 | 88.16 |
| patched-4 | patched | 6.18.64-1.qubes.fc41.x86_64 | DONE | 80 | 3 x 60 | 0.020 | 0.000 | 0.105 | 0.399 | 1.6 | 538 | 2.43 | 84.40 |

C-state columns: share of time in each state over the window (xenpm get-cpuidle-states deltas), mean over the physical CPUs, only for states every CPU has; states only some CPUs have are reported per CPU 0 in the table below. PC/CC columns: package/core residency of the first CPU's package as % of wall time (absent when Xen reports none).

Per module variant, all windows of all runs: mean (min-max over windows).

| metric | patched (2 runs, 6 windows, rings 80) | stock (2 runs, 6 windows, rings 80) |
|---|---|---|
| wake-ups/s per ring | 0.020 (0.006-0.045) | 9.621 (9.615-9.633) |
| all rings, wake-ups/s | 2 (0-4) | 770 (769-771) |
| % of rings with 0 wake-ups in the window | 89.38 (81.25-93.75) | 0.00 (0.00-0.00) |
| busiest ring, wake-ups/s | 0.238 (0.100-0.399) | 9.720 (9.629-9.980) |
| wake-ups/s per ring, 1-vCPU qubes | 0.024 (0.007-0.056) | 9.621 (9.615-9.637) |
| wake-ups/s per ring, 4-vCPU qubes | 0.005 (0.000-0.015) | 9.618 (9.614-9.630) |
| dom0 context switches/s | 546 (522-575) | 1938 (1865-2002) |
| physical CPU idle entries/s, all CPUs (xenpm transitions) | 1577 (1504-1639) | 2892 (2737-3106) |
| C0 share of CPU time (mean over CPUs), % | 2.48 (2.35-2.66) | 3.93 (3.76-4.08) |
| C1 share of CPU time (mean over CPUs), % | 84.72 (83.86-85.31) | 88.26 (88.05-88.47) |
| CPU 0 C0 share of time, % | 2.14 (1.92-2.42) | 3.93 (3.22-5.04) |
| CPU 0 C1 share of time, % | 21.06 (16.19-25.45) | 49.19 (46.71-50.80) |
| CPU 0 C2 share of time, % | 47.42 (43.09-51.12) | 41.92 (37.77-46.58) |
| CPU 0 C3 share of time, % | 29.38 (22.68-37.26) | 4.96 (0.98-8.44) |

Per disk and qube size: wake-ups/s per ring, mean over rings and windows (min-max over ring-windows), and ring-windows with 0 wake-ups.

| qube vCPUs | disk | patched | stock |
|---|---|---|---|
| 1 | xvda | 0.097 (0.000-0.399), 51/96 zero | 9.638 (9.599-9.980), 0/96 zero |
| 1 | xvdb | 0.000 (0.000-0.000), 96/96 zero | 9.615 (9.613-9.631), 0/96 zero |
| 1 | xvdc | 0.000 (0.000-0.000), 96/96 zero | 9.616 (9.613-9.632), 0/96 zero |
| 1 | xvdd | 0.000 (0.000-0.000), 96/96 zero | 9.616 (9.613-9.648), 0/96 zero |
| 4 | xvda | 0.019 (0.000-0.100), 18/24 zero | 9.624 (9.613-9.782), 0/24 zero |
| 4 | xvdb | 0.000 (0.000-0.000), 24/24 zero | 9.616 (9.613-9.632), 0/24 zero |
| 4 | xvdc | 0.000 (0.000-0.000), 24/24 zero | 9.614 (9.613-9.615), 0/24 zero |
| 4 | xvdd | 0.000 (0.000-0.000), 24/24 zero | 9.617 (9.613-9.632), 0/24 zero |

Interrupts and IPIs per second (dom0 /proc/interrupts):

| line | stock-1 | patched-2 | stock-3 | patched-4 |
|---|---|---|---|---|
| 120 xen-percpu -virq timer0 | 194.1 | 82.5 | 189.3 | 77.6 |
| 121 xen-percpu -ipi spinlock0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 122 xen-percpu -ipi resched0 | 1.7 | 1.7 | 1.7 | 1.6 |
| 123 xen-percpu -ipi callfunc0 | 0.1 | 0.1 | 0.1 | 0.1 |
| 124 xen-percpu -ipi callfuncsingle0 | 126.9 | 40.4 | 126.1 | 40.3 |
| 125 xen-percpu -ipi irqwork0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 126 xen-percpu -virq timer1 | 185.7 | 72.0 | 186.3 | 68.9 |
| 127 xen-percpu -ipi resched1 | 1.3 | 1.2 | 1.1 | 1.1 |
| 128 xen-percpu -ipi callfunc1 | 0.1 | 0.1 | 0.1 | 0.1 |
| 129 xen-percpu -ipi callfuncsingle1 | 116.7 | 30.0 | 108.6 | 32.2 |
| 130 xen-percpu -ipi irqwork1 | 0.0 | 0.0 | 0.0 | 0.0 |
| 131 xen-percpu -virq timer2 | 189.4 | 77.7 | 197.8 | 73.6 |
| 132 xen-percpu -ipi resched2 | 1.6 | 1.5 | 1.4 | 1.5 |
| 133 xen-percpu -ipi callfunc2 | 0.1 | 0.1 | 0.1 | 0.1 |
| 134 xen-percpu -ipi callfuncsingle2 | 113.6 | 34.1 | 110.9 | 31.4 |
| 135 xen-percpu -ipi irqwork2 | 0.0 | 0.0 | 0.0 | 0.0 |
| 136 xen-percpu -virq timer3 | 187.8 | 63.3 | 188.0 | 77.8 |
| 137 xen-percpu -ipi resched3 | 1.3 | 1.2 | 1.3 | 1.1 |
| 138 xen-percpu -ipi callfunc3 | 0.1 | 0.1 | 0.1 | 0.1 |
| 139 xen-percpu -ipi callfuncsingle3 | 109.1 | 28.0 | 100.0 | 27.3 |
| 140 xen-percpu -ipi irqwork3 | 0.0 | 0.0 | 0.0 | 0.0 |
| 141 xen-percpu -virq timer4 | 197.1 | 75.4 | 186.5 | 67.2 |
| 142 xen-percpu -ipi resched4 | 1.6 | 1.8 | 1.6 | 1.3 |
| 143 xen-percpu -ipi callfunc4 | 0.1 | 0.1 | 0.1 | 0.1 |
| 144 xen-percpu -ipi callfuncsingle4 | 109.9 | 33.3 | 114.8 | 28.5 |
| 145 xen-percpu -ipi irqwork4 | 0.0 | 0.0 | 0.0 | 0.0 |
| 146 xen-percpu -virq timer5 | 196.0 | 83.1 | 173.7 | 72.2 |
| 147 xen-percpu -ipi resched5 | 1.3 | 1.2 | 1.4 | 1.3 |
| 148 xen-percpu -ipi callfunc5 | 0.1 | 0.1 | 0.1 | 0.1 |
| 149 xen-percpu -ipi callfuncsingle5 | 110.6 | 26.5 | 108.8 | 25.9 |
| 150 xen-percpu -ipi irqwork5 | 0.0 | 0.0 | 0.0 | 0.0 |
| 151 xen-percpu -ipi spinlock1 | 0.0 | 0.0 | 0.0 | 0.0 |
| 152 xen-percpu -ipi spinlock2 | 0.0 | 0.0 | 0.0 | 0.0 |
| 153 xen-percpu -ipi spinlock3 | 0.0 | 0.0 | 0.0 | 0.0 |
| 154 xen-percpu -ipi spinlock4 | 0.0 | 0.0 | 0.0 | 0.0 |
| 155 xen-percpu -ipi spinlock5 | 0.0 | 0.0 | 0.0 | 0.0 |
| CAL Function call interrupts | 687.5 | 192.8 | 670.0 | 186.3 |
| LOC Local timer interrupts | 0.0 | 0.0 | 0.0 | 0.0 |
| RES Rescheduling interrupts | 8.8 | 8.6 | 8.5 | 8.0 |
| THR Threshold APIC interrupts | 0.0 | 0.0 | 0.0 | 0.0 |

