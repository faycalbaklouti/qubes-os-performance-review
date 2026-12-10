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
| f-stock-1 | stock | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| f-patched-1 | patched | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |
| f-stock-1 | stock | MATCH | MATCH | MATCH | MATCH | yes | 0 | yes |

## Counts per measurement window (min-max over pairs)

IRQs = dom0 interrupts on the event channel of this qube's qubes-guid (one per notification the GUI agent sends dom0). Wakeups = voluntary context switches of the qubes-guid main thread. Agent IRQs = notifications dom0 sent the agent. Per-event values divide by the input events dom0 sent.

| Load | Arm | Windows | IRQs | IRQs/event | Wakeups | Wakeups/event | Syscalls/event | CPU ms | Agent IRQs | Received/sent |
|---|---|---|---|---|---|---|---|---|---|---|
| idle | stock | 1 | 0 | n/a | 32 | n/a | n/a | 0 | 0 | n/a |
| idle | patched | 1 | 0 | n/a | 32 | n/a | n/a | 0 | 0 | n/a |
| motion | stock | 1 | 3003 | 1.001 | 6006 | 2.002 | 2.00 | 360 | 3000 | 3001/3000 |
| motion | patched | 1 | 1 | 0.000 | 3004 | 1.001 | 0.00 | 220 | 3000 | 3001/3000 |

- idle: IRQs: no clear difference (ranges overlap, median +0); wakeups: no clear difference (ranges overlap, median +0%)
- motion: IRQs lower with the patch (ranges do not overlap, median -100%); wakeups lower with the patch (ranges do not overlap, median -50%)

## Functional checks

| Check | stock | patched |
|---|---|---|
| launch | PASS: pid=98819 xid=164 irqs=[209] argv=MATCH config=MATCH env=MATCH creds=MATCH uprobes=yes | PASS: pid=99833 xid=165 irqs=[209] argv=MATCH config=MATCH env=MATCH creds=MATCH uprobes=yes |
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
| copy-qube-to-dom0-small | PASS: bytes=32 bytes=32 sha256=9f28ebf9cce9e9ab source=perf2bm-guid-1 | PASS: bytes=32 bytes=32 sha256=5068fe60cd372a3a source=perf2bm-guid-1 |
| copy-qube-to-dom0-big | PASS: bytes=60000 bytes=60000 sha256=21a96c7a042bbc70 source=perf2bm-guid-1 | PASS: bytes=60000 bytes=60000 sha256=8978b529d4ad055a source=perf2bm-guid-1 |
| paste-dom0-to-qube-small | PASS: GOT 32 bytes | PASS: GOT 32 bytes |
| paste-dom0-to-qube-big | PASS: GOT 60000 bytes | PASS: GOT 60000 bytes |
| uprobes-paste-big | INFO: UPROBES vwrite=22 vwrite_partial=0 vwrite_neg=0 vspace=35 vspace_zero=1 vblocking=0 vwait=19 xwrite=22 lost_lines=0 | INFO: UPROBES vwrite=26 vwrite_partial=18 vwrite_neg=0 vspace=0 vspace_zero=0 vblocking=52 vwait=18 xwrite=26 lost_lines=0 |
| pause-burst | PASS: sent=2000 received=2001 (nothing lost) drain_ms=80 max_gap_ms=0; SENT motion count=2000 seconds=3.999 rate_asked=500 rate_done=500.2 window=0x40001ba area=464x3 | PASS: sent=2000 received=2001 (nothing lost) drain_ms=88 max_gap_ms=0; SENT motion count=2000 seconds=3.999 rate_asked=500 rate_done=500.2 window=0x40001bc area=464x3 |
| pause-paste-big | PASS: GOT 60000 bytes | PASS: GOT 60000 bytes |
| uprobes-pause-paste | INFO: UPROBES vwrite=12 vwrite_partial=0 vwrite_neg=0 vspace=22 vspace_zero=7 vblocking=0 vwait=0 xwrite=12 lost_lines=0 | INFO: UPROBES vwrite=19 vwrite_partial=8 vwrite_neg=0 vspace=0 vspace_zero=0 vblocking=38 vwait=0 xwrite=19 lost_lines=0 |
| agent-kill-ring-full | INFO: after the kill: alive-not-connected pid=98819 arm=stock; after the agent restart: restarted pid=98819 arm=stock connected=yes; SENT motion count=400 seconds=0.7 | INFO: after the kill: alive-not-connected pid=99833 arm=patched; after the agent restart: restarted pid=99833 arm=patched connected=yes; SENT motion count=400 seconds |
| window-after-agent-restart | PASS: WIN 0x3e00190 x=4 y=55 w=480 h=320 viewable=1 or=0 title=perf2bm-guid-fnk2 | PASS: WIN 0x3e00190 x=4 y=55 w=480 h=320 viewable=1 or=0 title=perf2bm-guid-fnk2 |
| agent-restart-flood-r1 | INFO: restarted pid=98819 arm=stock connected=yes; flood: SENT motion count=60000 seconds=6.000 rate_asked=10000 rate_done=9999.9 window=0x3e00198 area=464x304 distin | INFO: restarted pid=99833 arm=patched connected=yes; flood: SENT motion count=60000 seconds=6.000 rate_asked=10000 rate_done=9999.8 window=0x3e00198 area=464x304 dist |
| shutdown-flood | INFO: qubes-guid gone 5 s after the shutdown began; dom0 windows of perf2bm-guid-1 left: 0; alive flag: gone; guid log: libvchan_is_eof/Icon size: 128x128/domain dead | INFO: qubes-guid gone 5 s after the shutdown began; dom0 windows of perf2bm-guid-1 left: 0; alive flag: gone; guid log: libvchan_is_eof/Icon size: 128x128/domain dead |

- agent restarted under a pointer flood: stock {'restarted': 1}; patched {'restarted': 1}

## guid log lines that appear in only one arm (numbers and hex masked)

- only stock (2 kinds): `Operation refused by domN` x3 / `Pasting from perfNbm-guid-N to perfNbm-guid-N is denied by policies` x3
- only patched (0 kinds): none

## Verdict

CLAIM: with the patch, dom0 took fewer event-channel interrupts per pointer event on this host (ranges do not overlap); see the table for the size. Counts transfer to other machines, times do not.
