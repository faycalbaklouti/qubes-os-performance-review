# qubes-gui-daemon "ask for vchan read events only when the ring is full" on bare metal: results

Run on 2026-12-10 from 18:52 to 19:33 UTC on the rented bare-metal Qubes OS R4.3.2 host. Label: REAL HW (bare metal, rented server). This is a live measurement: rebuilt stock and patched `qubes-guid` binaries were swapped in for one throwaway qube on real Xen, and XTest input went through the real GUI path.

## Result

On this host the patch removes the event-channel interrupt that dom0's `qubes-guid` took for about every message it sent the qube (one per pointer move, 0.78 to 1.00 per key message). With stock, 3000 pointer moves cost 3002 to 3003 interrupts and 6005 to 6006 wakeups of the daemon. With the patch they cost 0 interrupts and 3003 wakeups at 100 moves per second (1 and 3004 at 1000 moves per second, and in the smoke pass). 500 key presses cost 781 to 999 interrupts and 1283 to 1501 wakeups with stock, and 0 interrupts and 502 wakeups with the patch. The stock and patched ranges are far apart in all 3 interleaved pairs. Idle time gave the same counts in both arms, and terminal output gave overlapping ones (238 to 240 interrupts against 238 to 241). The change does not touch either.

The patched daemon passed all 18 pass/fail checks, and so did stock. They cover windows, the clipboard both ways at 32 and 60000 bytes (the ring holds 4096), the tray icon, a pointer burst and a 60000-byte paste into a paused qube, and a new window after the agent was killed with a full ring. Three agent restarts and a shutdown under a pointer flood have no pass rule. They ended the same way in both arms (see below). uprobes show that each arm's full-ring code path ran.

One expected difference did not appear. When the GUI agent restarted under a flood, stock did not exit: both arms reconnected in all 4 tries. So this run shows the patch removing work, not fixing a failure a user would see. A kit bug broke qube starts for 5 minutes during the smoke pass. It was fixed, and the host is back as found (see the last sections).

## How it ran

| Item | Value |
|---|---|
| Host | OVH RISE-1: Xeon E-2386G (6 CPUs, `smt=off`), 32 GiB, GIGABYTE MX33-BS1 server board. dom0's X server draws on the ASPEED AST2500 BMC VGA (no GPU). |
| Software | Qubes OS R4.3.2, Xen 4.19.6-7, dom0 kernel 6.18.64-1.qubes.fc41, qubes-gui-daemon 4.3.20-1.fc41, qubes-core-dom0 4.3.53, qubes-core-admin-client 4.3.36, qubes-libvchan-xen 4.2.8, Xorg 21.1.23, xfwm4 4.18.0. Template fedora-44-xfce (PVH, kernel 6.18.64-1.fc41, qubes-core-agent 4.3.48 according to its update log). The template's GUI agent version was not recorded. |
| Arms | Both rebuilt from the signed 4.3.20-1.fc41 SRPM with the shipped compiler, so the patch is the only difference. stock `88101a878c3c1bec1538dd3626cd6e2f33bcbdf382eee856a97fce4f6bd9a339`, patched `d58d658c9c67ee3dac088866375da35cf8a83207c9383a2f5c172ffdea04be7e`. The stock rebuild has the same code as the shipped binary (`.text` is byte-identical; 21 loaded bytes differ, the build ID and one ELF header field). The patched build differs from it in `write_data()` and in alignment padding of one other function. This is qubes-gui-daemon 4.3.20, not `main`. The files the PR changes are identical in v4.3.20 and `main`, but `gui-daemon/xside.c` is not (`main` adds image paste). Each launch checked the sha256 of `/proc/PID/exe`, and the arm's marker was checked after every window. |
| Qube | `perf2bm-guid-1`: fedora-44-xfce, 2 vCPUs, 4000 MB fixed (no memory balancing), no network. Its `gui` feature was off, so the session's qvm-start-daemon never started a daemon for it. |
| Launch | qvm-start-daemon's own `start_gui_for_vm()`, run as `user` with the watcher's environment, inside a private mount namespace that binds the arm over `/usr/bin/qubes-guid`. All 8 launches of the full run (6 A/B, 2 functional) and the 5 of the smoke pass matched the stock daemon's argv, `-C` config, environment and credentials, with no bind mount in dom0's own namespace. After each of the 8 agent restarts in the full run, the daemon re-executed itself and was still the same arm. |
| Order | 3 pairs: stock first in pairs 1 and 3, patched first in pair 2. Every arm ran in a freshly started qube and ended with `qvm-shutdown` while its windows were open (halted in 3 to 4 s). |
| Loads | idle: 30 s. motion: 3000 pointer moves at 100/s. motionfast: 3000 at 1000/s. keys: 500 key presses at 25/s. term: a terminal in the qube printing for 30 s. dom0 sends the input with XTest onto the qube's window, so every event takes the real path: dom0 X server, `qubes-guid`, vchan, GUI agent, the qube's X server, a counting window. |
| Counters | dom0 interrupts on this daemon's `evtchn:qubes-guid` line in `/proc/interrupts`. Voluntary context switches of its main thread (wakeups). Read and write calls from `/proc/PID/io`. CPU ticks. The agent's own `evtchn` interrupts in the qube. Motion and key events the qube window received. |

## Counts per input event (3 interleaved pairs, min to max)

Each cell is the range over the 3 windows of that load and arm. "Per event" divides by the input events dom0 sent: a pointer move is one message to the qube, a key press is two (press and release).

| Load | Arm | Interrupts | Per event | Wakeups | Per event | Read and write calls | CPU ms | Agent interrupts | Received |
|---|---|---|---|---|---|---|---|---|---|
| motion: 3000 moves at 100/s | stock | 3002 to 3003 | 1.00 | 6005 to 6006 | 2.00 | 6005 to 6008 | 370 to 410 | 3000 | 3001 |
| | patched | 0 | 0 | 3003 | 1.00 | 1 | 250 to 260 | 3000 | 3001 |
| motionfast: 3000 moves at 1000/s | stock | 3003 | 1.00 | 6005 to 6006 | 2.00 | 6008 | 130 to 330 | 3000 | 3001 |
| | patched | 1 | 0.00 | 3004 | 1.00 | 4 | 80 to 190 | 2999 to 3000 | 3001 |
| keys: 500 key presses at 25/s | stock | 781 to 999 | 1.56 to 2.00 | 1283 to 1501 | 2.57 to 3.00 | 2062 to 2498 | 90 to 110 | 500 | 500 |
| | patched | 0 | 0 | 502 | 1.00 | 500 | 50 to 60 | 500 | 500 |
| term: 30 s of terminal output | stock | 238 to 240 | | 238 to 240 | | 714 to 720 | 30 to 40 | 0 | |
| | patched | 238 to 241 | | 238 to 241 | | 714 to 723 | 30 to 40 | 0 | |
| idle: 30 s | stock | 0 | | 32 | | 0 | 0 | 0 | |
| | patched | 0 | | 32 | | 0 | 0 to 10 | 0 | |

For motion, motionfast and keys, interrupts, wakeups and read and write calls are lower with the patch, and the stock and patched ranges do not overlap. For idle and term the ranges overlap. CPU time is lower with the patch for motion and keys on this host and overlaps for motionfast. CPU time depends on the machine, so it is reported, not claimed. The qube window counted one motion event more than was sent in every window of both arms, and exactly the 500 key presses.

Why the counts look like this, from the source of Xen 4.19's libxenvchan (`tools/libs/vchan/io.c`) and qubes-gui-daemon 4.3.20. Stock `write_data()` calls `libvchan_buffer_space()` before every write. That call always sets libxenvchan's "notify me when you have read" flag, so the agent sends dom0 an event after reading each message. That costs one interrupt per message and a second wakeup of the daemon on top of the one for the input itself. Handling the event is `libxenvchan_wait()`: one read and one write on the event-channel device, which matches the two read and write calls per interrupt that stock shows. The patch writes without blocking, and a non-blocking libxenvchan write sets that flag only when the data does not fit in the ring. The events dom0 sends the agent (one per pointer move or key press) are the same in both arms. In both arms the daemon also makes one more write call per key press (2062 = 2 x 781 + 500).

## Functional checks

Every PASS/FAIL check passed in both arms, in the full run and in the smoke pass after the fixes listed below.

| Check | What it checks | stock | patched |
|---|---|---|---|
| launch | the arm runs with the stock daemon's argv, config, environment and credentials | PASS | PASS |
| window-create, window-content | the qube's window appears in dom0 with its colour (`cc8800`) | PASS | PASS |
| resize-from-qube, move-from-qube | the dom0 window follows | PASS | PASS |
| resize-from-dom0, move-from-dom0 | the qube window follows | PASS | PASS |
| close-from-dom0, close-from-qube | the app gets the delete event; the dom0 window goes | PASS | PASS |
| tray-icon, tray-remove | a docked 22x22 icon appears and goes when the app exits | PASS | PASS |
| copy-qube-to-dom0-small, -big | 32 and 60000 bytes; sha256 equal | PASS | PASS |
| paste-dom0-to-qube-small, -big | 32 and 60000 bytes; sha256 equal | PASS | PASS |
| pause-burst | 2000 moves sent while the qube is paused. After unpause 2001 arrived (none lost), all within 77 ms (stock) and 69 ms (patched) of the first, with no gap of 1 ms or more. A lost wakeup would stall the backlog until the daemon's 1 s poll timeout. | PASS | PASS |
| pause-paste-big | a 60000-byte paste while the qube is paused arrives intact after unpause | PASS | PASS |
| window-after-agent-restart | a new window appears after the agent was killed with a full ring and restarted | PASS | PASS |

That is 18 checks per arm. The agent and shutdown checks report what happened rather than pass or fail; they are in the section after next.

## Which code paths ran

uprobes worked in this PV dom0, so the full-ring proof uses them. The kit counted calls into libvchan-xen and libxenvchan, for this daemon only, while a 60000-byte paste went through the 4096-byte ring or the qube was paused:

| Moment | Arm | `libvchan_write` | Cut short by a full ring | `libvchan_buffer_space` (returned 0) | `libvchan_set_blocking` | `libvchan_wait` |
|---|---|---|---|---|---|---|
| 60000-byte paste | stock | 22 | 0 | 40 (3) | 0 | 22 |
| | patched | 25 | 17 | 0 | 50 | 16 |
| 2000-move burst, qube paused | stock | 1201 | 0 | 6990 (5571) | 0 | 985 |
| | patched | 6834 | 6544 | 0 | 13668 | 968 |
| 60000-byte paste, qube paused | stock | 12 | 0 | 22 (7) | 0 | 0 |
| | patched | 19 | 8 | 0 | 38 | 0 |

Stock's full-ring path ran: `libvchan_buffer_space` reported no room, and the data waited in the daemon's own buffer. The patched path ran: `libvchan_write` came back short because the ring was full, and the patched daemon never called `libvchan_buffer_space`. No write returned an error in either arm, and the trace lost no events. The call counts follow the number of input events, so neither arm spun while the ring was full. The paused paste arrived intact in both arms (sha256 equal), which is the same proof without uprobes. The trace timestamps show no stall either. After the unpause in the 2000-move burst, the patched daemon wrote the 52028 queued bytes in 66 ms (84 ms in the smoke pass), through 966 (1077) writes that a full ring cut short, each followed by an event from the agent. The longest gap between two library calls was 0.9 ms (0.6 ms). Stock took 74 ms (76 ms). The unpaused 60000-byte paste left the daemon through the ring 1.1 to 1.4 ms after its first write, in both arms and both passes.

## Agent restart and shutdown under a pointer flood

The restart check runs `systemctl restart qubes-gui-agent` in the qube 1 s into a 6 s flood of 60000 pointer moves at 10000/s.

| Check | stock | patched |
|---|---|---|
| agent stopped, 400 moves to fill the ring, agent killed, then restarted | reconnected, same process, same arm | reconnected, same process, same arm |
| agent restarted under the flood, 3 times (plus 1 in the smoke pass) | reconnected 3 of 3 (4 of 4) | reconnected 3 of 3 (4 of 4) |
| `qvm-shutdown` under the flood | daemon gone after 5 s, no windows left | daemon gone after 5 s, no windows left |

The model test predicted that stock exits when the agent goes away during a flood: a write that finds the vchan closed ends in `exit(0)` with `EOF` in the log. In all 4 restarts stock noticed the closed vchan in its wait loop (`libvchan_is_eof` in the log) and re-executed itself. The patched daemon logs the same line whether or not a write found the vchan closed first, so this run cannot tell whether the patch's new branch in `write_data()` ran. Stock took the exit path once, in 1 of its 2 shutdowns under the flood (the full run; in the smoke pass it restarted): its log has `EOF`, the only log line that appears in one arm only. There the qube is going away anyway. In both arms the daemon was gone after 5 s and no window was left. The patched daemon re-executed itself once more, logged `domain dead` and `Failed to connect to gui-agent`, and left `/run/qubes/guid-booting.<domid>` behind, as stock does at every normal shutdown. This run therefore does not show the patch fixing a visible restart failure. Catching that race would need many more restarts.

## What this does and does not show

It shows, on one real machine, how many event-channel interrupts and wakeups dom0's `qubes-guid` spends per pointer and key event with and without the patch, for one PVH qube and synthetic input. Interrupt and wakeup counts per event follow from the protocol and should hold on other hardware. CPU time and latency depend on the machine; they are reported but not claimed.

It shows that the patched daemon passed every functional check listed above on this host: windows, the clipboard both ways (including 60000 bytes through a 4096-byte ring), tray icons, a paused qube, the agent killed with a full ring, agent restarts under load, and shutdown under load. Both arms' full-ring code paths ran and delivered the data intact.

It does not show a visible failure that the patch fixes; see the previous section. It does not cover a daemon built from `main` (this run used 4.3.20; `main` adds image paste, a larger write through the same path), HVM qubes with a stubdomain, a GUI domain other than dom0 (sys-gui), the socket backend, or real desktop workloads. The machine is a server board whose dom0 X server draws on a BMC VGA, not a laptop or desktop GPU. A lost wakeup would show up as a stall of about 1 s. None appeared, but that does not prove none can happen.

## Problems during the run and kit changes

Details are in `KIT-HISTORY.md`. Every step after a change was rerun.

1. A kit bug changed the host for about 5 minutes. The clipboard restore at the end of the first stock functional run used `cp -a BACKUP/. /run/qubes/`. The backup directory was empty, so that copied the directory's own owner and mode onto `/run/qubes`: 2770 root:qubes became 755 root:root at about 19:00:13. The next qube start failed ("Cannot execute qubesdb-daemon"; the qubesdb log says `bind() failed: Permission denied`). I put `/run/qubes` back to 2770 root:qubes at 19:05:23. The original value comes from `/usr/lib/tmpfiles.d/qubes.conf` and from the `rpm -V` baseline recorded on this host before this run. Nothing else used the host in that window, and the only effect was the failed start of the throwaway qube. The restore now copies files one by one, and the restore proof prints `/run/qubes`.
2. The first paste checks pasted text back into the qube it came from. Qubes refuses that by design ("Pasting from perf2bm-guid-1 to perf2bm-guid-1 is denied by policies"), so stock failed them correctly. The checks now paste text held in dom0's clipboard, written the way the clipboard widget's "Copy dom0 clipboard" writes it.
3. The qube window counts one motion event more than were sent in every burst, in both arms. The paused-burst check now tests for loss (received at least sent) instead of exact equality.
4. The pointer flood for the agent-restart and shutdown checks ended after 1.5 s, about when the agent restart began. It now runs for 6 s (60000 moves at 10000/s), so the restart happens in the middle of it.
5. `analyze.py` counted the copy of the previous daemon's log, taken before each functional launch, under the next arm. That hid stock's `EOF` line. It was fixed after the run and re-run on the collected data, without host access.
6. ShellCheck notes from the dry runs, with no change in behavior.

## Host restored

The kit's restore ran at 19:32:26 UTC and printed its proof in `results/full-1/restore.txt`. A separate read-only receipt from 19:32:59 is in `results/full-1/restore-receipt.txt`. Both show the host as it was before this run.

| Item | State after the run |
|---|---|
| Qubes | `qvm-ls`: dom0, default-dvm, fedora-44-xfce. Running: dom0 only. `perf2bm-guid-1` removed; no perf2bm LVs. |
| `qubes-guid` | `/usr/bin/qubes-guid` sha256 `dbc92861...2d04` = the RPM's digest; `rpm -V qubes-gui-daemon` clean. No process has a mount on it, and no kit daemon is left, so every qube started from now on gets the stock daemon. |
| Mounts and probes | `/run/perf2bm-guid` unmounted and gone. No uprobes, no tracing instance. |
| dom0 files | `rpm -V qubes-core-dom0` shows only `.M.......  /var/run/qubes`, as before this run. `/run/qubes` is 2770 root:qubes. No perf2bm files in /tmp or /run; the kit directory was removed. No clipboard files, as found. |
| Services | qubesd, qubes-qmemman, qubes-db-dom0, qubes-qrexec-policy-daemon and lightdm active. The qvm-start-daemon watcher is still pid 2220. |
| Screen saver | Found active (screen blanked) and not inhibited. Restored the same: active, not inhibited, timeout 600 s, DPMS on, the same three processes (2214, 2222, 2232), no poke loop left. During the measurements it was off and the root grab showed 32 colours. |
| Logs | Kernel warnings since 18:52 are audit rate-limit notes and one console-backend `device forcefully removed` line per throwaway qube domain. `xl dmesg` shows boot messages only. |

## Files

| Path | What |
|---|---|
| `results/full-1/` | The full run: `all.console.log`, `RESULTS-draft.md` (from `analyze.py`), `dom0/` (every raw file from dom0: counters, launch records, guid logs, uprobe counts), `restore.txt`, `restore-receipt.txt`, `KIT-MANIFEST-at-run.sha256`. |
| `results/smoke-1/` | The smoke pass: 1 pair of idle and motion, functional checks with 1 agent restart. The `attempt1-*` files and `dom0/func-attempt1/` are the first functional run, which hit problems 1 and 2. |
| `results/preflight-1/` | The first preflight. |
| `KIT-HISTORY.md` | Kit changes made during the run. |
| `TEST-PLAN.md` | The test plan. |

