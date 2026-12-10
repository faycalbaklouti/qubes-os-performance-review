# Test plan: qubes-gui-daemon "ask for vchan read events only when the ring is full" on bare metal

This run puts the change into a real `qubes-guid` on the bare-metal Qubes OS 4.3.2 host for the first time. It answers two questions. Does the patched daemon still do everything the stock one does (windows, clipboard, tray, a full ring, agent restarts, shutdown)? And how many event-channel interrupts and wakeups does it save per input event? Counts are the main result because they transfer to other machines; times do not.

Both arms are rebuilt from the signed v4.3.20 SRPM with the shipped compiler, so the patch is the only difference between them. The stock rebuild loads the same bytes as the shipped `/usr/bin/qubes-guid`, except its build ID and one ELF header byte (see RESULTS.md).

## How each arm runs

| Step | What happens | Why |
|---|---|---|
| Throwaway qube | `perf2bm-guid-1` from fedora-44-xfce, no network, 4000 MB fixed, marked `perf2bm-throwaway=1`. | Every script refuses qubes without that mark. |
| No stock daemon | Its `gui` feature is set to false after one normal start (`capture`). | `qvm-start --no-guid` does not exist in core-admin-client 4.3.36. qvm-start-daemon skips qubes whose `gui` feature is false. In the qube the feature only changes `qubes.WaitForSession` (returns at once). |
| Launch | `launch.sh` runs qvm-start-daemon's own `start_gui_for_vm()` as the desktop user, with the watcher's exact environment. | Same argv, same `-C` config file, same monitor layout as a normal start. |
| Arm swap | A private mount namespace bind-mounts the arm over `/usr/bin/qubes-guid` for that daemon only. | `restart_guid()` runs `execv("/usr/bin/qubes-guid")`. Without the namespace, an agent restart would silently switch to the distro binary. The rest of dom0 keeps seeing the packaged file, and the namespace ends with the daemon. |
| Binaries | `/run/perf2bm-guid`, a 64 MiB tmpfs, holds the arms as root:qubes 4750 (the packaged mode). | `qubes-guid` is setuid root until it connects. /tmp and /run are nosuid. |
| Identity | Each rebuilt arm ends with `PERF2GUID-ARM=stock` or `=patched`, appended after the ELF image. | `grep -a -o 'PERF2GUID-ARM=[a-z]*' /proc/PID/exe` names the running arm. The loaded bytes do not change. |

Nothing of this survives a reboot: the tmpfs, the namespaces, the uprobes and the clipboard files all live in memory. `restore` removes them anyway and prints proof.

## Checks mapped to steps

The checks come from earlier reviews of the change and from the PR draft's "Before leaving draft" list.

| Ask | Step | Pass rule (both arms unless noted) |
|---|---|---|
| Link and run `qubes-guid` with the change on Xen, with normal input | `ab` and `func`: each arm launched and driven with pointer, keys, terminal output | Launch fidelity all MATCH. Every window runs to its end with the arm unchanged (marker checked after each window). |
| Paste a clipboard larger than the ring | `func`: `copy-qube-to-dom0-big` (qube to dom0), `paste-dom0-to-qube-big` (60000 bytes from dom0's clipboard, ring 4096 bytes) | sha256 of what arrives equals what was sent. |
| Pause the qube while it has windows | `func`: `pause-burst` (2000 pointer moves while paused), `pause-paste-big` (60000-byte paste while paused) | Daemon alive. Paste checksum equal. Burst: PASS if the window received at least the 2000 moves sent (the qube side adds one motion per burst); fewer is reported as CHECK with both counts. |
| Prove the full-ring path ran | `func`: uprobes on `libvchan_write` (size, return), `libvchan_buffer_space` (return), `libvchan_set_blocking`, `libvchan_wait`, during the paused paste and burst | Patched: `vwrite_partial` > 0 (writes cut short because the ring was full). Stock: `vspace_zero` > 0 (no room, data stayed queued). If uprobes do not work on this dom0, the proof is the paused paste: 60000 bytes cannot fit a 4096-byte ring, so they waited in the daemon's buffer and still arrived intact. |
| No lost wakeup (the model cannot show the real race) | `pause-burst`: qube-side timestamps of every received event | `max_gap_ms` well under the daemon's 1000 ms poll timeout in both arms. A lost wakeup shows up as a stall near 1 s. |
| Restart the agent with the ring full | `func`: `agent-kill-ring-full` (agent stopped, 400 moves fill the ring, agent killed, then restarted) | Expected the same in both arms: the daemon restarts and reconnects (`restarted`), and a new window appears afterwards. |
| Restart the agent with room in the ring | `func`: `agent-restart-flood-r1..r3` (agent restarted 1 s into a 6 s flood: 60000 moves at 10000/s) | Expected difference. Stock: `exited` in most repetitions (EOF while writing hits `exit(0)`). Patched: `restarted` in all. Any patched exit fails the change. |
| Qube shut down while windows are open | `ab`: every arm ends with `qvm-shutdown` with windows open. `func`: `shutdown-flood` (`qvm-shutdown` 1 s into the same 6 s flood) | Daemon gone within 30 s, no dom0 windows left, alive flag gone. Log lines per arm compared. |
| Count `qubes-guid` wakeups per input event, before and after | `ab`: 3 interleaved pairs (order alternates), loads idle, motion (3000 at 100/s), motionfast (3000 at 1000/s), keys (500 at 25/s), term | See "Counts" below. |
| Keep the evidence tier honest | `analyze`: claim gate | Draft says "not claimed" unless launches all MATCH, no window lost its arm, motion ranges do not overlap, and both arms delivered the same number of events. |

Extra functional checks:

| Check | Step | Pass rule |
|---|---|---|
| Window create, content | `window-create`, `window-content` | dom0 window appears; GetImage top colour `cc8800` (the window's fill). Needs the screen saver off. |
| Resize and move from the qube | `resize-from-qube`, `move-from-qube` | dom0 window follows within 10 s. |
| Resize and move from dom0 | `resize-from-dom0`, `move-from-dom0` | Qube window gets the new size and position within 10 s. |
| Close from dom0, close from the qube | `close-from-dom0` (WM_DELETE_WINDOW), `close-from-qube` | delete-event reaches the qube app; dom0 window gone. |
| Clipboard both ways | `copy-qube-to-dom0-small/big`, `paste-dom0-to-qube-small/big` | Checksums equal. The paste text is put into dom0's clipboard the way the clipboard widget's "Copy dom0 clipboard" does (source `dom0`), because Qubes refuses to paste into the qube the text came from. dom0's clipboard files are backed up first and put back at the end. |
| Tray icon | `tray-icon`, `tray-remove` | Docked dom0 window with `_XEMBED_INFO` and more than one colour; gone after the app exits. |
| guid log lines per arm | `analyze` | Lists line kinds seen in one arm only (numbers masked). Expected: `EOF` only in stock. |
| Screen saver | `ssoff` before, `restore` after | State recorded; deactivated; root grab shows more than one colour; `--poke` every 30 s; restored as found. |

## Counts

Per measurement window, for the test qube's daemon only:

| Counter | Source | Meaning |
|---|---|---|
| Event-channel interrupts | dom0 `/proc/interrupts`, the `evtchn:qubes-guid` line that appeared at launch | Notifications the agent sent dom0. The change removes the "I read your data" notification after each message. |
| Wakeups | `voluntary_ctxt_switches` of the daemon's main thread | Each sleep in `poll()` that ended. |
| Syscalls | `/proc/PID/io` syscr + syscw | Read and write calls. |
| CPU | `/proc/PID/stat` utime + stime | Reported, not used for the verdict. |
| Agent interrupts | qube `/proc/interrupts`, the agent's `evtchn:` line | Notifications dom0 sent the agent; expected unchanged. |
| Received | the qube window's own motion and key counts | Proves both arms carried the same input. |

What the source and the model predict:

| Load | Stock | Patched |
|---|---|---|
| motion, keys | About 1 interrupt per message (up to 2 if the agent reads the header and body separately) | Close to 0 per message |
| motionfast | Fewer per message if the agent batches reads | Close to 0 per message |
| idle, term | Same as patched | Same as stock (the change only affects dom0-to-qube writes) |

The model test on the real v4.3.20 source showed 3 notification requests and 1 agent event per message for stock, and none for the patched code. Wakeups may fall by less than interrupts, because an event that arrives while the daemon is still awake costs no extra wakeup.

## What a result does and does not show

The result is a real-hardware count for one machine and one window load. Interrupt and wakeup counts per input event should hold on other hardware; CPU time and latency will not. A clean functional run shows the patch did not break the paths it touches on this host. It does not cover HVM qubes with stubdomains, a GUI qube other than dom0, or the socket backend.
