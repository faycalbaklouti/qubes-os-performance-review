# A/B results: results

Arms are kit builds of the same source tree: `stock` (no patch), `p1` (patch 1/2 only), `patched` (series v3); `distro` is the signed Qubes module. Wake-ups are voluntary + involuntary context switches of each ring thread per second.

## (a) idle wake-ups and C-states

| arm (label) | module | kernel | status | rings | windows x s | mean wakeups/s per ring | median | p95 | max | all rings wakeups/s | dom0 ctxt/s | C0 % | C1 % | C2 % | C3 % | PC2 % | PC6 % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| stock-1 | stock | 6.18.64-1.qubes.fc41.x86_64 | DONE | 44 | 2 x 10 | 9.824 | 9.869 | 10.064 | 10.065 | 432.3 | 5543 | 2.11 | 17.08 | 11.39 | 69.42 | 87.96 | 55.46 |
| patched-2 | patched | 6.18.64-1.qubes.fc41.x86_64 | DONE | 44 | 2 x 10 | 0.000 | 0.000 | 0.000 | 0.000 | 0.0 | 5209 | 2.00 | 8.82 | 5.88 | 83.30 | 91.77 | 69.34 |

C-state columns: share of each CPU's idle-state residency over the window (xenpm get-cpuidle-states deltas, mean over CPUs). PC/CC columns: package/core residency of the first CPU's package as % of wall time.

Interrupts and IPIs per second (dom0 /proc/interrupts):

| line | stock-1 | patched-2 |
|---|---|---|
| 48 xen-percpu-virq timer0 | 840.6 | 416.7 |
| 49 xen-percpu-ipi callfuncsingle0 | 420.3 | 208.5 |

## (b) checksummed I/O

| arm (label) | module | status | kernel problem lines | qubes | reported | ok | bad | xvdb_rings_with_io | tail_wakeups_per_10s |
|---|---|---|---|---|---|---|---|---|---|
| stock-1 | stock | DONE | 0 | 2 | 2 | 12 | 0 | 5/5 | 1920,1887 |
| patched-2 | patched | DONE | 0 | 2 | 2 | 12 | 0 | 0/5 | 0,0 |

## (h) S3 capability

| arm (label) | module | status | kernel problem lines | firmware_s3 | kernel_s3 | real_s3_run |
|---|---|---|---|---|---|---|
| s3 | distro | DONE | 0 | yes | yes | no |

