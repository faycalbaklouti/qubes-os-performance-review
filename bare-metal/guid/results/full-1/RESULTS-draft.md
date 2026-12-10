# qubes-guid vchan change on bare metal: draft results (analyze.py)

- GUID MATCH: dom0 runs the shipped binary the kit was built against (4.3.20-1.fc41)
- PKG qubes-gui-daemon-4.3.20-1.fc41.x86_64
- PKG qubes-gui-daemon-selinux-4.3.20-1.fc41.x86_64
- PKG xen-hypervisor-4.19.6-7.fc41.x86_64
- KERNEL running=6.18.64-1.qubes.fc41.x86_64 CONFIG_UPROBES=y CONFIG_UPROBE_EVENTS=y 
- SELINUX Disabled label=?
- screen saver state-after-off: The screensaver is inactive The screensaver is not inhibited; root grab 32 colours
- screen saver state-after-restore: The screensaver is active The screensaver is not inhibited; root grab 1 colours

## Launch fidelity (each launch against the stock daemon that capture.sh recorded)

| Launch | Arm | argv | -C config | environment | credentials | namespace bind | binds in dom0 namespace | cgroup moved |
|---|---|---|---|---|---|---|---|---|
| p1-patched | patched | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| p1-stock | stock | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| p2-patched | patched | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| p2-stock | stock | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| p3-patched | patched | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| p3-stock | stock | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| f-patched-1 | patched | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| f-stock-1 | stock | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |

## Counts per measurement window (min-max over pairs)

IRQs = dom0 interrupts on the event channel of this qube's qubes-guid (one per notification the GUI agent sends dom0). Wakeups = voluntary context switches of the qubes-guid main thread. Agent IRQs = notifications dom0 sent the agent. Per-event values divide by the input events dom0 sent.

| Load | Arm | Windows | IRQs | IRQs/event | Wakeups | Wakeups/event | Syscalls/event | CPU ms | Agent IRQs | Received/sent |
|---|---|---|---|---|---|---|---|---|---|---|
| idle | stock | 3 | 0-0 (median 0) | n/a | 32-32 (median 32) | n/a | n/a | 0-0 (median 0) | 0-0 (median 0) | n/a |
| idle | patched | 3 | 0-0 (median 0) | n/a | 32-32 (median 32) | n/a | n/a | 0-10 (median 10) | 0-0 (median 0) | n/a |
| motion | stock | 3 | 3002-3003 (median 3002) | 1.001-1.001 (median 1.001) | 6005-6006 (median 6005) | 2.002-2.002 (median 2.002) | 2.00-2.00 (median 2.00) | 370-410 (median 400) | 3000-3000 (median 3000) | 9003/9000 |
| motion | patched | 3 | 0-0 (median 0) | 0.000-0.000 (median 0.000) | 3003-3003 (median 3003) | 1.001-1.001 (median 1.001) | 0.00-0.00 (median 0.00) | 250-260 (median 260) | 3000-3000 (median 3000) | 9003/9000 |
| motionfast | stock | 3 | 3003-3003 (median 3003) | 1.001-1.001 (median 1.001) | 6005-6006 (median 6005) | 2.002-2.002 (median 2.002) | 2.00-2.00 (median 2.00) | 130-330 (median 320) | 3000-3000 (median 3000) | 9003/9000 |
| motionfast | patched | 3 | 1-1 (median 1) | 0.000-0.000 (median 0.000) | 3004-3004 (median 3004) | 1.001-1.001 (median 1.001) | 0.00-0.00 (median 0.00) | 80-190 (median 100) | 2999-3000 (median 3000) | 9003/9000 |
| keys | stock | 3 | 781-999 (median 983) | 1.562-1.998 (median 1.966) | 1283-1501 (median 1483) | 2.566-3.002 (median 2.966) | 4.12-5.00 (median 4.93) | 90-110 (median 100) | 500-500 (median 500) | 1500/1500 |
| keys | patched | 3 | 0-0 (median 0) | 0.000-0.000 (median 0.000) | 502-502 (median 502) | 1.004-1.004 (median 1.004) | 1.00-1.00 (median 1.00) | 50-60 (median 60) | 500-500 (median 500) | 1500/1500 |
| term | stock | 3 | 238-240 (median 239) | n/a | 238-240 (median 239) | n/a | n/a | 30-40 (median 30) | 0-0 (median 0) | n/a |
| term | patched | 3 | 238-241 (median 240) | n/a | 238-241 (median 240) | n/a | n/a | 30-40 (median 30) | 0-0 (median 0) | n/a |

- idle: IRQs: no clear difference (ranges overlap, median +0); wakeups: no clear difference (ranges overlap, median +0%)
- motion: IRQs lower with the patch (ranges do not overlap, median -100%); wakeups lower with the patch (ranges do not overlap, median -50%)
- motionfast: IRQs lower with the patch (ranges do not overlap, median -100%); wakeups lower with the patch (ranges do not overlap, median -50%)
- keys: IRQs lower with the patch (ranges do not overlap, median -100%); wakeups lower with the patch (ranges do not overlap, median -66%)
- term: IRQs: no clear difference (ranges overlap, median +0%); wakeups: no clear difference (ranges overlap, median +0%)

## Functional checks

| Check | stock | patched |
|---|---|---|
| launch | PASS: pid=105420 xid=173 irqs=[209] argv=MATCH config=MATCH env=MATCH creds=MATCH uprobes=yes | PASS: pid=106520 xid=174 irqs=[209] argv=MATCH config=MATCH env=MATCH creds=MATCH uprobes=yes |
| window-create | PASS: WIN 0x4000192 x=4 y=55 w=480 h=320 viewable=1 or=0 title=perf2bm-guid-fn1 | PASS: WIN 0x4000192 x=4 y=55 w=480 h=320 viewable=1 or=0 title=perf2bm-guid-fn1 |
| window-content | PASS: COLOURS 0x4000192 distinct=1 top=cc8800 share=1.000 | PASS: COLOURS 0x4000192 distinct=1 top=cc8800 share=1.000 |
| resize-from-qube | PASS: WIN 0x4000192 x=4 y=55 w=640 h=400 viewable=1 or=0 title=perf2bm-guid-fn1 | PASS: WIN 0x4000192 x=4 y=55 w=640 h=400 viewable=1 or=0 title=perf2bm-guid-fn1 |
| move-from-qube | PASS: dom0 position 4,55 -> 300,200 | PASS: dom0 position 4,55 -> 300,200 |
| resize-from-dom0 | PASS: qube window conf=[300, 200, 560, 360] | PASS: qube window conf=[300, 200, 560, 360] |
| move-from-dom0 | PASS: qube window position 300,200 -> 204,174 | PASS: qube window position 300,200 -> 204,174 |
| close-from-dom0 | PASS: the qube window got delete-event and its dom0 window is gone | PASS: the qube window got delete-event and its dom0 window is gone |
| close-from-qube | PASS: dom0 window gone | PASS: dom0 window gone |
| tray-icon | PASS: TRAY 0x40001a2 22x22 viewable=1 parent_is_root=0 distinct=2 top=ff0000  | PASS: TRAY 0x40001a2 22x22 viewable=1 parent_is_root=0 distinct=2 top=ff0000  |
| tray-remove | PASS: tray window gone | PASS: tray window gone |
| copy-qube-to-dom0-small | PASS: bytes=32 bytes=32 sha256=b8e9f682f392eaac source=perf2bm-guid-1 | PASS: bytes=32 bytes=32 sha256=d26c48487ee2a28f source=perf2bm-guid-1 |
| copy-qube-to-dom0-big | PASS: bytes=60000 bytes=60000 sha256=3efdd708fc7c2dca source=perf2bm-guid-1 | PASS: bytes=60000 bytes=60000 sha256=5bb6e445d63f3165 source=perf2bm-guid-1 |
| paste-dom0-to-qube-small | PASS: GOT 32 bytes | PASS: GOT 32 bytes |
| paste-dom0-to-qube-big | PASS: GOT 60000 bytes | PASS: GOT 60000 bytes |
| uprobes-paste-big | INFO: UPROBES vwrite=22 vwrite_partial=0 vwrite_neg=0 vspace=40 vspace_zero=3 vblocking=0 vwait=22 xwrite=22 lost_lines=0 | INFO: UPROBES vwrite=25 vwrite_partial=17 vwrite_neg=0 vspace=0 vspace_zero=0 vblocking=50 vwait=16 xwrite=25 lost_lines=0 |
| pause-burst | PASS: sent=2000 received=2001 (nothing lost) drain_ms=77 max_gap_ms=0; SENT motion count=2000 seconds=3.999 rate_asked=500 rate_done=500.2 window=0x40001bc area=464x3 | PASS: sent=2000 received=2001 (nothing lost) drain_ms=69 max_gap_ms=0; SENT motion count=2000 seconds=3.999 rate_asked=500 rate_done=500.2 window=0x40001bc area=464x3 |
| pause-paste-big | PASS: GOT 60000 bytes | PASS: GOT 60000 bytes |
| uprobes-pause-paste | INFO: UPROBES vwrite=12 vwrite_partial=0 vwrite_neg=0 vspace=22 vspace_zero=7 vblocking=0 vwait=0 xwrite=12 lost_lines=0 | INFO: UPROBES vwrite=19 vwrite_partial=8 vwrite_neg=0 vspace=0 vspace_zero=0 vblocking=38 vwait=0 xwrite=19 lost_lines=0 |
| agent-kill-ring-full | INFO: after the kill: alive-not-connected pid=105420 arm=stock; after the agent restart: restarted pid=105420 arm=stock connected=yes; SENT motion count=400 seconds=0 | INFO: after the kill: alive-not-connected pid=106520 arm=patched; after the agent restart: restarted pid=106520 arm=patched connected=yes; SENT motion count=400 secon |
| window-after-agent-restart | PASS: WIN 0x3e00191 x=4 y=55 w=480 h=320 viewable=1 or=0 title=perf2bm-guid-fnk2 | PASS: WIN 0x3e00190 x=4 y=55 w=480 h=320 viewable=1 or=0 title=perf2bm-guid-fnk2 |
| agent-restart-flood-r1 | INFO: restarted pid=105420 arm=stock connected=yes; flood: SENT motion count=60000 seconds=6.000 rate_asked=10000 rate_done=9999.9 window=0x3e00198 area=464x304 disti | INFO: restarted pid=106520 arm=patched connected=yes; flood: SENT motion count=60000 seconds=6.000 rate_asked=10000 rate_done=9999.9 window=0x3e00198 area=464x304 dis |
| agent-restart-flood-r2 | INFO: restarted pid=105420 arm=stock connected=yes; flood: SENT motion count=60000 seconds=6.000 rate_asked=10000 rate_done=9999.9 window=0x3e00192 area=464x304 disti | INFO: restarted pid=106520 arm=patched connected=yes; flood: SENT motion count=60000 seconds=6.000 rate_asked=10000 rate_done=9999.8 window=0x3e00192 area=464x304 dis |
| agent-restart-flood-r3 | INFO: restarted pid=105420 arm=stock connected=yes; flood: SENT motion count=60000 seconds=6.000 rate_asked=10000 rate_done=9999.9 window=0x3e00192 area=464x304 disti | INFO: restarted pid=106520 arm=patched connected=yes; flood: SENT motion count=60000 seconds=6.000 rate_asked=10000 rate_done=9999.9 window=0x3e00192 area=464x304 dis |
| shutdown-flood | INFO: qubes-guid gone 5 s after the shutdown began; dom0 windows of perf2bm-guid-1 left: 0; alive flag: gone; guid log: EOF/ | INFO: qubes-guid gone 5 s after the shutdown began; dom0 windows of perf2bm-guid-1 left: 0; alive flag: gone; guid log: libvchan_is_eof/Icon size: 128x128/domain dead |

- agent restarted under a pointer flood: stock {'restarted': 3}; patched {'restarted': 3}

## guid log lines that appear in only one arm (numbers and hex masked)

- only stock (1 kinds): `EOF` x1
- only patched (0 kinds): none

## Verdict

CLAIM: with the patch, dom0 took fewer event-channel interrupts per pointer event on this host (ranges do not overlap); see the table for the size. Counts transfer to other machines, times do not.
