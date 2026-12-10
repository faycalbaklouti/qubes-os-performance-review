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
| idle | stock | 3 | 18-28 (median 25) | n/a | 24-37 (median 24) | n/a | n/a | 400-400 (median 400) | 10-10 (median 10) | n/a |
| idle | patched | 3 | 18-29 (median 21) | n/a | 21-38 (median 27) | n/a | n/a | 400-400 (median 400) | 10-10 (median 10) | n/a |
| motion | stock | 3 | 3017-3027 (median 3018) | 1.006-1.009 (median 1.006) | 6038-6040 (median 6038) | 2.013-2.013 (median 2.013) | 6.03-6.03 (median 6.03) | 400-400 (median 400) | 3010-3010 (median 3010) | 9000/9000 |
| motion | patched | 3 | 46-59 (median 47) | 0.015-0.020 (median 0.016) | 3061-3068 (median 3063) | 1.020-1.023 (median 1.021) | 6.03-6.03 (median 6.03) | 400-400 (median 400) | 3010-3010 (median 3010) | 9000/9000 |
| motionfast | stock | 3 | 3016-3024 (median 3016) | 1.005-1.008 (median 1.005) | 6022-6039 (median 6037) | 2.007-2.013 (median 2.012) | 6.03-6.03 (median 6.03) | 400-400 (median 400) | 3010-3010 (median 3010) | 9000/9000 |
| motionfast | patched | 3 | 54-58 (median 57) | 0.018-0.019 (median 0.019) | 3051-3057 (median 3052) | 1.017-1.019 (median 1.017) | 6.03-6.03 (median 6.03) | 400-400 (median 400) | 3010-3010 (median 3010) | 9000/9000 |
| keys | stock | 3 | 518-521 (median 520) | 1.036-1.042 (median 1.040) | 1023-1035 (median 1031) | 2.046-2.070 (median 2.062) | 6.15-6.15 (median 6.15) | 400-400 (median 400) | 510-510 (median 510) | 1500/1500 |
| keys | patched | 3 | 25-27 (median 27) | 0.050-0.054 (median 0.054) | 526-532 (median 527) | 1.052-1.064 (median 1.054) | 6.15-6.15 (median 6.15) | 400-400 (median 400) | 510-510 (median 510) | 1500/1500 |
| term | stock | 3 | 136-148 (median 141) | n/a | 30-36 (median 31) | n/a | n/a | 400-400 (median 400) | 10-10 (median 10) | n/a |
| term | patched | 3 | 137-148 (median 139) | n/a | 21-38 (median 29) | n/a | n/a | 400-400 (median 400) | 10-10 (median 10) | n/a |

- idle: IRQs: no clear difference (ranges overlap, median -16%); wakeups: no clear difference (ranges overlap, median +12%)
- motion: IRQs lower with the patch (ranges do not overlap, median -98%); wakeups lower with the patch (ranges do not overlap, median -49%)
- motionfast: IRQs lower with the patch (ranges do not overlap, median -98%); wakeups lower with the patch (ranges do not overlap, median -49%)
- keys: IRQs lower with the patch (ranges do not overlap, median -95%); wakeups lower with the patch (ranges do not overlap, median -49%)
- term: IRQs: no clear difference (ranges overlap, median -1%); wakeups: no clear difference (ranges overlap, median -6%)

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

CLAIM: with the patch, dom0 took fewer event-channel interrupts per pointer event on this host (ranges do not overlap); see the table for the size. Counts transfer to other machines, times do not.
