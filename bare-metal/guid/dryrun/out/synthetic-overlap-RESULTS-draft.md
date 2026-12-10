# qubes-guid vchan change on bare metal: draft results (analyze.py)

- GUID MATCH: dom0 runs the shipped binary the kit was built against (4.3.20-1.fc41)
- PKG qubes-gui-daemon-4.3.20-1.fc41.x86_64
- screen saver state-after-off: The screensaver is inactive; root grab 27 colours
- screen saver state-after-restore: The screensaver is active; root grab 1 colours

## Launch fidelity (each launch against the stock daemon that capture.sh recorded)

| Launch | Arm | argv | -C config | environment | credentials | namespace bind | binds in dom0 namespace | cgroup moved |
|---|---|---|---|---|---|---|---|---|
| p1-patched | patched | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| p1-stock | stock | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| p2-patched | patched | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| p2-stock | stock | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| p3-patched | patched | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| p3-stock | stock | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |

## Counts per measurement window (min-max over pairs)

IRQs = dom0 interrupts on the event channel of this qube's qubes-guid (one per notification the GUI agent sends dom0). Wakeups = voluntary context switches of the qubes-guid main thread. Agent IRQs = notifications dom0 sent the agent. Per-event values divide by the input events dom0 sent.

| Load | Arm | Windows | IRQs | IRQs/event | Wakeups | Wakeups/event | Syscalls/event | CPU ms | Agent IRQs | Received/sent |
|---|---|---|---|---|---|---|---|---|---|---|
| idle | stock | 3 | 10-40 (median 25) | n/a | 30-37 (median 33) | n/a | n/a | 400-400 (median 400) | 10-10 (median 10) | n/a |
| idle | patched | 3 | 15-45 (median 20) | n/a | 21-27 (median 22) | n/a | n/a | 400-400 (median 400) | 10-10 (median 10) | n/a |
| motion | stock | 3 | 3010-3040 (median 3025) | 1.003-1.013 (median 1.008) | 6024-6033 (median 6033) | 2.008-2.011 (median 2.011) | 6.03-6.03 (median 6.03) | 400-400 (median 400) | 3010-3010 (median 3010) | 9000/9000 |
| motion | patched | 3 | 3015-3045 (median 3020) | 1.005-1.015 (median 1.007) | 6036-6040 (median 6037) | 2.012-2.013 (median 2.012) | 6.03-6.03 (median 6.03) | 400-400 (median 400) | 3010-3010 (median 3010) | 9000/9000 |
| motionfast | stock | 3 | 3010-3040 (median 3025) | 1.003-1.013 (median 1.008) | 6021-6032 (median 6022) | 2.007-2.011 (median 2.007) | 6.03-6.03 (median 6.03) | 400-400 (median 400) | 3010-3010 (median 3010) | 9000/9000 |
| motionfast | patched | 3 | 3015-3045 (median 3020) | 1.005-1.015 (median 1.007) | 6023-6040 (median 6026) | 2.008-2.013 (median 2.009) | 6.03-6.03 (median 6.03) | 400-400 (median 400) | 3010-3010 (median 3010) | 9000/9000 |
| keys | stock | 3 | 510-540 (median 525) | 1.020-1.080 (median 1.050) | 1027-1040 (median 1038) | 2.054-2.080 (median 2.076) | 6.15-6.15 (median 6.15) | 400-400 (median 400) | 510-510 (median 510) | 1500/1500 |
| keys | patched | 3 | 515-545 (median 520) | 1.030-1.090 (median 1.040) | 1021-1038 (median 1031) | 2.042-2.076 (median 2.062) | 6.15-6.15 (median 6.15) | 400-400 (median 400) | 510-510 (median 510) | 1500/1500 |
| term | stock | 3 | 130-160 (median 145) | n/a | 21-23 (median 22) | n/a | n/a | 400-400 (median 400) | 10-10 (median 10) | n/a |
| term | patched | 3 | 135-165 (median 140) | n/a | 21-38 (median 22) | n/a | n/a | 400-400 (median 400) | 10-10 (median 10) | n/a |

- idle: IRQs: no clear difference (ranges overlap, median -20%); wakeups lower with the patch (ranges do not overlap, median -33%)
- motion: IRQs: no clear difference (ranges overlap, median -0%); wakeups higher with the patch (ranges do not overlap, median +0%)
- motionfast: IRQs: no clear difference (ranges overlap, median -0%); wakeups: no clear difference (ranges overlap, median +0%)
- keys: IRQs: no clear difference (ranges overlap, median -1%); wakeups: no clear difference (ranges overlap, median -1%)
- term: IRQs: no clear difference (ranges overlap, median -3%); wakeups: no clear difference (ranges overlap, median +0%)

## Functional checks

| Check | stock | patched |
|---|---|---|
| launch | PASS: synthetic | PASS: synthetic |
| window-create | PASS: synthetic | PASS: synthetic |
| window-content | PASS: synthetic | PASS: synthetic |
| resize-from-qube | PASS: synthetic | PASS: synthetic |
| close-from-dom0 | PASS: synthetic | PASS: synthetic |
| tray-icon | PASS: synthetic | PASS: synthetic |
| paste-dom0-to-qube-big | PASS: synthetic | PASS: synthetic |
| pause-burst | PASS: synthetic | PASS: synthetic |
| uprobes-paste-big | INFO: UPROBES vwrite=40 vwrite_partial=0 | INFO: UPROBES vwrite=40 vwrite_partial=15 |
| agent-restart-flood-r1 | INFO: exited pid=4242 | INFO: restarted pid=4242 |
| agent-restart-flood-r2 | INFO: exited pid=4242 | INFO: restarted pid=4242 |
| agent-restart-flood-r3 | INFO: exited pid=4242 | INFO: restarted pid=4242 |

- agent restarted under a pointer flood: stock {'exited': 3}; patched {'restarted': 3}

## guid log lines that appear in only one arm (numbers and hex masked)

- only stock (1 kinds): `EOF` x1
- only patched (1 kinds): `Failed to connect to gui-agent` x1

## Verdict

CLAIM: fewer qubes-guid wakeups NOT CLAIMED: motion IRQ ranges overlap.
