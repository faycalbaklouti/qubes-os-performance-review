# Adversarial verification: `notes/audio.md` (verifier: anthropic/claude-fable-5-2, 2026-12-08)

Scope: every finding in `notes/audio.md`, the three patches and the tests under `audio/`.
My own tests and raw outputs are in `verify-audio-fable/` (2.9 MB). Nothing was changed in the lab
dom0 or in any qube; dom0 was only read (`/proc`, `rpm -q`, `qvm-features`).

## Verdict table

| # | Finding | Verdict | One-line reason |
|---|---|---|---|
| 1 | Journal warning on every audio cycle while recording with no mic | **CONFIRMED-WITH-CORRECTIONS** | Code, patch and test are right. The size of the problem is overstated: 19/s was measured, the table says 47-190/s and 50-300 MB/h (never measured). |
| 2 | No minimum quantum in PVH qubes | **CONFIRMED-WITH-CORRECTIONS (proposal only, not ready to ship)** | Code facts are right. The saving was measured only with a synthetic 5.8 ms client, the latency cost was not measured, the patch copies only half of PipeWire's VM rule, and no browser/WebRTC test exists although this exact setting was disabled upstream after a release-blocker regression. |
| 3a | GLib adapter costs many extra `write()` calls per event | **CONFIRMED-WITH-CORRECTIONS** | Real GLib behaviour, still present in GLib `main`. With real libpulse traffic the gain is about 5-6x fewer writes, not "20 -> 1"; CPU gain is about 1.5 ms/s on the AWS host. |
| 3b | Patch: switch pacat to `pa_mainloop`, "untrusted data handled exactly as before" | **REFUTED as written (do not ship)** | The patched daemon hangs for good after a PulseAudio/pipewire-pulse reconnect. Shown with the real pacat source before/after the patch. While hung it does not process microphone enable/disable from dom0. |
| 4 | pacat started for service qubes that never play sound | **CONFIRMED-WITH-CORRECTIONS** | True. Idle cost re-measured at 0.20 wakeups/s per pacat, not 0.55-0.65. |
| 5-10 | Minor items | 5, 6, 7 **CONFIRMED** (source); 8, 9, 10 **UNVERIFIABLE here** (not re-checked, reporter marks 9 unverified) | |
| - | "Idle and corked cost nothing" | **CONFIRMED** | Qube side re-measured on real hardware, dom0 side re-measured in the lab, both consistent with the code. |

## Finding 3b: the main-loop patch hangs the dom0 audio daemon after a reconnect (REFUTED)

**What I ran** (`verify-audio-fable/reconnect/run-reconnect-test.sh`, output in `RESULT.txt`).
The real `pulse/pacat-simple-vchan.c` at upstream `4d8c251` ("pre") and the same file with
`audio/patches/qubes-gui-daemon/0001-*.patch` applied ("post"), both built with
`-Wall -Wextra -Werror`, linked against real libpulse 16.1 and a private PulseAudio with a null sink.
libvchan and QubesDB are stubs (`stubs.c`): the vchan event fd is a blocking eventfd, which behaves
like `/dev/xen/evtchn` (read blocks until an event is pending). The only source change besides the
patch is the pidfile path. Sequence: connect, send one vchan event, make the server drop the client
connection (`pacmd kill-client`, which pacat sees as `PA_ERR_CONNECTIONTERMINATED`, the same as a
pipewire-pulse restart), send one more vchan event.

```
===== pre (upstream 4d8c251, GLib adapter)
event before reconnect: wait enter=1 return=1 syscall=7
reconnect lines: 1
ONE event after reconnect: wait enter=2 return=2 syscall=7 (3 s later)
9 s later: syscall=7 -> back in the main loop (responsive)
===== post (patched, pa_mainloop)
event before reconnect: wait enter=1 return=1 syscall=271
reconnect lines: 1
ONE event after reconnect: wait enter=3 return=2 syscall=0 (3 s later)
9 s later: syscall=0 -> HUNG in read() inside libvchan_wait: no timer, no QubesDB mic control, no PulseAudio I/O
```

Evidence tier: source-bound before/after test on the AWS host with stubbed vchan. It is **not** a
live Qubes test. The dom0 library (pulseaudio-libs 17.0) has the same dispatch code (checked in the
v17.0 source, see below).

**Why it happens.**
- `pulseaudio_reconnect()` (`pacat-simple-vchan.c:125-155`) drops the streams and the context but
  never frees `u->play_stdio_event` or `u->rec_stdio_event`. `play_stdio_event` is freed only in the
  `PA_STREAM_TERMINATED` callback (`:528-531`), which never runs here because the stream is unref'd
  directly. After the new connection is ready, new events are created on the same two vchan fds
  (`:565`, `:802`). From then on each vchan fd has two io events, and each callback starts with a
  blocking `libvchan_wait()` (`:426`, `:444`; `qubes-core-vchan-xen:vchan/io.c:159` ->
  `libxenvchan_wait` -> blocking `xenevtchn_pending`).
- libpulse's GLib adapter runs **one** io event per dispatch and then goes back to `poll()`
  (PulseAudio 17.0 `src/pulse/glib-mainloop.c:579-584`: callback, `revents = 0`, `return TRUE`), and
  GLib refreshes every `revents` on the next poll. The first callback consumes the event, the
  duplicate is never called. That is why upstream survives its own leak.
- `pa_mainloop` runs **every** io event that was ready in the same poll
  (`src/pulse/mainloop.c:657-684`, `dispatch_pollfds`). The duplicate callback is called with a stale
  `revents` and blocks in `read()` until the qube sends another event.
- Small model of just this difference: `verify-audio-fable/t/dupio.c` (`glib`: OK, `native`: HANG).

**What a user would see.** After `systemctl --user restart pipewire-pulse` in dom0 (or in sys-audio),
a pipewire update, or a pipewire-pulse crash, the pacat of every running qube blocks at its next
vchan event. During playback it limps (it only runs when the qube sends an event); when the qube
goes quiet it stops completely: the 5-second EOF timer, PulseAudio I/O and the QubesDB watch are all
stuck behind the blocked read.

**Security side.** The patch does not change how vchan data is read or checked (the diff touches only
loop creation, run, quit and free; `process_playback_data`, `send_rec_data` and the command parser
are untouched), and it adds no parsing, mapping or privilege. But the claim "recording permission
handling is unchanged" is not fully true: `control_socket_callback` (`:936-973`), which applies
`/audio-input-config/<vm>` changes, runs on the same single thread. While the patched daemon is
blocked, a microphone detach in dom0 is not processed until the qube sends the next event. No
audio is forwarded while it is blocked (same thread), and I did **not** demonstrate any audio
reaching a qube after a detach, so I claim no leak; upstream already has a similar delay when
`libvchan_write` blocks on a full record ring (`:398`, default `-b` mode, dom0 starts pacat with
`-l` only). It is still a behaviour change on the permission path and one more reason not to ship
the patch as is.

**Other points on the patch.**
- Does pacat rely on GLib for anything else? No. There is no `GSource`, `g_timeout`, GLib signal
  handling or D-Bus in the file. The two vchan fds, the two xenstore watch fds used during the async
  connect, the QubesDB watch fd and the 5-second timer are all registered through `pa_mainloop_api`
  (`io_new`/`time_new`), so they move with the API. GLib is otherwise used only for `GMutex`
  (the process has one thread once connected). What it does rely on, silently, is the adapter's
  one-event-per-poll dispatch described above.
- The patch comment says it clears the loop pointer so the `goto main` path cannot double-free. That
  is incomplete. `pa_mainloop_new()` can return NULL (pipe creation fails, `mainloop.c:472-476`);
  `g_main_loop_new`/`pa_glib_mainloop_new` could not in practice. On a second pass the `quit:` path
  then uses stale `u.control_socket_event`, `time_event`, `u.play_ctrl_event`, `u.rec_ctrl_event`
  through a `u.mainloop_api` that points into the freed loop (`:1335-1365`). Reachable only when the
  process is out of file descriptors; source reading only, no impact demonstrated.
- Back-pressure is unchanged: pacat still reads from the vchan only what PulseAudio can accept.
- Fairness changes slightly in the good direction: in a model (`t/starve.c`) with one fd flooded,
  another fd waits about 2 ms under the GLib adapter and about 8 us under `pa_mainloop`. Not a
  security issue either way.
- Pre-existing lead, source only, not tested: if the leaked `play_stdio_event` fires between the
  connection loss and the new stream, `vchan_play_callback` calls `pa_stream_writable_size(NULL)`
  (`:435`), which is an assertion failure in libpulse. This exists with both loops.

**What would make the patch acceptable.** First free both stdio events in `pulseaudio_reconnect()`
(a real upstream bug on its own), exit cleanly if `pa_mainloop_new()` fails, then rerun the reconnect
test above plus a live test (playback, pipewire-pulse restart, mic attach/detach, qube shutdown).

## Finding 3a: the GLib overhead itself (CONFIRMED-WITH-CORRECTIONS)

- The code citations are right: non-recursive source (`glib-mainloop.c:638`), one poll fd per io event
  (`:241`), GLib 2.82.5 `gmain.c:3336,3379` block/unblock around dispatch, `:3232-3290` remove/re-add
  every fd, `:4729-4731` and `:4792-4793` signal the wakeup eventfd each time. GLib `main` today still
  does this (`gmain.c:5161-5163,5224-5225`), so it is not fixed upstream.
- Reporter's benchmark reproduced: `glib 10.00 / 20.00`, `native 0.00 / 1.00` writes per event.
- Correction 1: that benchmark flatters `pa_mainloop`. `pa_mainloop_wakeup()` writes one byte to its
  pipe on every `io_enable`, `defer_enable` and `time_restart` (`mainloop.c:202,215,265,380,788-793`),
  and libpulse's socket code toggles `io_enable` several times per packet. With a real stream
  (`t/pabench.c`, pacat-like client, private PulseAudio, 130 requests/s, 47 "vchan" events/s):
  GLib 3486-4467 `write()`/s, `pa_mainloop` 648-776 `write()`/s; `poll` calls 2576 vs 1273 per 5 s;
  all syscalls 21333 vs 8088 per 5 s. So about 5-6x fewer writes and half the loop iterations.
- Correction 2: real pacat has 4 poll fds, so 8 eventfd writes per dispatch (lab dom0, connected idle
  pacat: 1.60 writes/s = 8 per 5 s tick), not 10.
- Does it matter on real hardware? Not measured there. On the AWS host the whole client used 0.16 s
  CPU per 20 s with GLib and 0.13 s with `pa_mainloop`, about 1.5 ms/s. The reporter's "0.4-4 ms/s"
  is plausible. This is a small cost; it does not justify a risky loop swap by itself.

## Finding 1: per-cycle warnings (CONFIRMED-WITH-CORRECTIONS)

- Code is as described (`qubes-pw-module.c:1197,1236,1303`), still present at upstream `2ff799a`.
- Test is genuinely fail-before/pass-after. My re-run in a copy (`verify-audio-fable/tests-copy`):
  `prefix: underrun=1000 nobuf=1000 overrun=1000 FAIL exit=1`, `postfix: 1 / 1 / 1 PASS exit=0`.
- Gap in the test: it would also pass if the patch silenced the warning forever. I added
  `tests-copy/test-reemit.c` (10 cycles, sleep 11 s, 10 cycles) against the patched module:
  second line logged with "(9 similar messages suppressed)", PASS. So the patch does what it says.
- Does the rate limit hide a security signal? No. The message lives in the qube's own journal, which
  is not a security control. What tells dom0 and the user that a qube tried to record without a
  microphone is the START command the agent sends on the stream state change
  (`qubes-pw-module.c:1079`, untouched): pacat logs "Recording requested but not allowed" and writes
  `/audio-input-request/<vm>` (`pacat-simple-vchan.c:461-472`), and on upstream main `mic.py:250-283`
  turns that into an `audio-input-blocked` event that the devices tray shows
  (`qui/devices/device_widget.py:160`). Note: the lab's gui-daemon 4.3.18 does not have that event
  yet (`grep -c audio-input-blocked mic.py` = 0), so on 4.3.18 the only dom0 trace is the pacat log
  line and the QubesDB key. The patch changes none of this, and it is qube-side only.
- Corrections to the numbers: the measured rate is 19 lines/s (381 in 20 s). The table's
  "47-190 entries/s" and "50-300 MB/h" are extrapolations to smaller quanta; bytes per journal entry
  were assumed (0.3-0.5 KB), never measured. At the measured rate the same arithmetic gives about
  20-35 MB/h and about 0.3 ms/s of journald CPU. The commit message says "23-190", the report table
  "47-190". Also, the case needs an app that records while the mic is detached; users in a call
  normally attach it.
- Nits: the first message also carries "(0 similar messages suppressed)"; the count for the last
  window is only printed with the next warning, which may be much later.

## Finding 2: minimum quantum 1024 (CONFIRMED-WITH-CORRECTIONS, proposal only)

- PVH has no DMI: confirmed on real hardware (`ls /sys/class/dmi` fails in disp4869,
  `/sys/hypervisor/type` = xen). PipeWire detects VMs only from four DMI files
  (1.2.8 `spa/plugins/support/cpu.c:133-170`; same in 1.6.2 `:139-176`). HVM qubes do have DMI
  ("Xen"), so by the same code they already get the VM rule (not tested live).
- What PipeWire does for a VM it detects is **two** settings: `default.clock.min-quantum = 1024`
  (`pipewire.conf.in:61-65`) **and** `pulse.min.quantum = 1024/48000` (`pipewire-pulse.conf.in:124-128`).
  The patch sets only the first, so "as in any VM that PipeWire detects" is half true. Without the
  second, pipewire-pulse first grants small buffers and then has to grow them at run time.
- Is the minimum honoured when an app asks for less? For ordinary latency requests yes (the report's
  own A/B shows `node.latency = 256/44100` requested and 46.9 cycles/s delivered). A client can
  still bypass it with `node.force-quantum` or the `clock.force-quantum` setting
  (1.6.2 `src/pipewire/context.c:1240-1241,1599-1604`). That is fine: it is a performance default
  inside the qube, not a security control; a hostile qube can signal the vchan at any rate anyway.
- History: PR #199 removed `rate = 44100`, `min-quantum = 512`, `max-quantum = 512` because it
  "totally break[s] Firefox's WebRTC implementation" (release blocker #8415) and left the minimum
  commented out on purpose. The PR does not say which of the three settings was at fault. The
  proposal therefore re-enables something the maintainer disabled, with no Firefox or Chromium
  WebRTC test. The report says so, but the finding should not be presented as a ready fix.
- Numbers: the arithmetic is consistent (172-188 cycles/s at 256 frames, 46.9 at 1024; qube
  330 -> 122 and dom0 about 200 -> 61 wakeups/s). But the A/B used `pacat --latency=4096`, a synthetic
  5.8 ms client, one or two runs with the lab at 892% load. No browser was measured; the report itself
  calls 512 frames "typical for WebRTC", where the gain would be about 2x, not 4x.
- Latency: "at most 16 ms more" was not measured. For PulseAudio-API clients the server also enlarges
  the client buffer when the quantum grows, so the real increase can be larger. Treat as unverified.
- Security: qube-side config only, dom0 untouched. Agreed.

## Finding 4 and the idle/corked claims

- Finding 4 confirmed: `qvm_start_daemon.py:865-875,925-930` checks only `audiovm` and the `audio`
  feature; lab sys-net has `service.minimal-netvm = 1` and still has a pacat. Re-measured over 30 s in
  the lab dom0: every idle pacat, connected or not, shows 0.20 voluntary context switches/s
  (report: 0.55-0.65 for unconnected ones) and 1.2-1.6 writes/s. The benefit is tiny; the
  attack-surface argument (no dom0 audio daemon waiting on a network-facing qube) is the better one.
- Idle: on real hardware (disp4869) pipewire and wireplumber made 0.00 context switches/s over 30 s
  and have used 0.02 s and 0.10 s CPU in 8.2 days. Matches the report.
- Corked: consistent with the code. The agent disarms its timer and sends CORK when the node stops
  (`qubes-pw-module.c:1023-1040,1058-1075`); pacat drains, then corks (`pacat-simple-vchan.c:486-500,
  293-344`). dom0 cost is the 5-second timer only (0.20/s re-measured).

## What I did not verify

- No live Qubes run of any patch (lab rules: no dom0 service restarts, no installs).
- Real-hardware CPU cost of findings 2 and 3; journal bytes per entry for finding 1.
- Whether the reconnect hang can be used to get audio after a mic detach: not demonstrated, not claimed.
- Minor items 8, 9, 10.
- GitHub API was rate-limited from the AWS host; #8415, #9383, #10063 and PR #199 were read from here.

## Files

`verify-audio-fable/reconnect/` (pre/post pacat sources, `stubs.c`, `run-reconnect-test.sh`,
`RESULT.txt`, logs), `verify-audio-fable/t/` (`dupio.c`, `pabench.c`, `starve.c`, results),
`verify-audio-fable/tests-copy/` (re-run of the reporter's tests, `test-reemit.c`),
`verify-audio-fable/ext/` (the PulseAudio 17.0, GLib 2.82.5 and PipeWire 1.2.8/1.6.2 files cited; the file named pw1612-cpu.c is the 1.6.2 tag).
