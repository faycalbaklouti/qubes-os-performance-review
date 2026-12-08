# Area: audio — Qubes audio virtualization (qube agent + per-qube audio daemon)

Reviewer: audio subagent, 2026-12-08. Follows `notes/BRIEF.md`.

**Bottom line.** When nothing plays, and when a stream is open but paused (corked), Qubes audio costs
nothing measurable in the qube and only 0.2 wakeups/s per qube in dom0. The waste shows up while audio
is in use:
1. A recording app in a qube with no microphone attached, which is the default, writes one journal
   warning on every audio cycle.
2. Qubes have no PipeWire minimum quantum, so low-latency apps make the qube and its dom0 daemon
   wake up about 4 times more often than in dom0's own audio graph.
3. The dom0 daemon's GLib event-loop setup makes 10–20 extra `write()` system calls per event.

All three have small, qube-side or daemon-internal fixes that do not touch any security boundary.

Upstream commits used (from `notes/upstream-commits.txt`): qubes-gui-agent-linux `2ff799a`,
qubes-gui-daemon `4d8c251`, qubes-core-admin-client `9bd168a`, qubes-core-admin-linux `a2ff2c3`,
qubes-core-vchan-xen `6a629c8`. External sources that were checked: GLib 2.82.5 `glib/gmain.c` (the
dom0 version, `glib2-2.82.5-1.fc41`), PulseAudio 17.0 `src/pulse/glib-mainloop.c` and
`src/pulse/mainloop.c`, and PipeWire 1.2.8 `spa/plugins/support/cpu.c`.

Evidence tiers used below: **[src]** source reading; **[lab]** live nested lab (Qubes 4.3.2: dom0
pipewire 1.2.8, qube pipewire 1.6.12, wireplumber 0.5.19, pipewire-qubes 4.3.21, qubes-audio-daemon
4.3.18); **[hw]** read-only /proc on the real-hardware dispVM `disp4869`; **[bench]** a microbenchmark
or deterministic unit test on the AWS host. Lab counts (wakeups, interrupts, system calls) are
meaningful. Lab CPU % is not: during most of my test windows the shared lab was saturated by other
sessions (sum of xentop CPU% 350–1000% on 10 pCPUs), so I report counts and per-event ratios.

## Ranked findings

| # | Finding | Evidence | Typical impact | Fix (prototype) | Security |
|---|---|---|---|---|---|
| 1 | Qube PipeWire module logs a warning **every audio cycle** while an app records and no mic is attached (the default). It does the same for playback "Overrun" and capture "out of buffers". `qubes-pw-module.c:1197,1236,1303` | [lab] 19 warnings/s (≈ cycle rate, 993 lines after ~1 min); [bench] 1000 cycles produce 1000 warnings before the fix and 1 after | Throughout every call or voice app with the mic detached: 47–190 journal entries/s, about 1–3 ms/s CPU and 50–300 MB/h journal writes per qube | Rate-limit to 1 message per 10 s with a suppressed count: `audio/patches/qubes-gui-agent-linux/0001-*.patch` (tested before/after) | Qube-only logging change. Mic gating in dom0 is unchanged. |
| 2 | Qubes have **no PipeWire minimum quantum**. PipeWire detects VMs only via DMI, which PVH qubes lack, and the Qubes setting is commented out. A low-latency app therefore makes the qube graph run at 256 frames, and dom0 `pacat-simple-vchan` wakes for every vchan write, even though dom0's own graph runs at 1024. `30_qubes.conf:4` | [lab] A/B with the same 5.8 ms client: dom0 pacat 194–217 → 61 wakeups/s, 156–172 → 38 event-channel IRQs/s, 2368–2691 → 917 writes/s. Qube graph 256-frame vs 1024-frame cycle: 330 vs 122 data-loop wakeups/s | WebRTC calls, games and WebAudio: about 300 fewer wakeups/s across the qube and dom0 per active qube. Adds up to 16 ms latency for those apps (the pipeline is already about 90 ms or more) | `default.clock.min-quantum = 1024`, the value dom0 already ships: `0002-*.patch` | Qube-side configuration only. dom0 is unchanged. |
| 3 | dom0 `pacat-simple-vchan` uses libpulse's GLib adapter. Its source is non-recursive, so GLib removes and re-adds every fd around each dispatch and signals its wakeup eventfd each time. `pacat-simple-vchan.c:65,1279-1293,1330`; GLib `gmain.c:3233-3290,4729-4731,4792-4793`; PA `glib-mainloop.c:638` | [lab] dom0 pacat: average write 7.7–7.9 B, about 10–15 writes per dispatch (vchan event or PulseAudio request), 730–2691 writes/s per playing qube. [bench] 10 writes/event (20 with a send) under GLib vs 0 (1) under `pa_mainloop` | Every qube that plays audio costs about 0.4–4 ms/s of dom0 CPU in useless system calls and roughly doubles main-loop iterations | Switch to libpulse `pa_mainloop`: `audio/patches/qubes-gui-daemon/0001-*.patch`. Compiles with `-Werror`; still needs a functional test on real Qubes | dom0 daemon event loop only. Untrusted data is read and checked exactly as before; nothing new is parsed, mapped or granted. |
| 4 | dom0 starts `pacat-simple-vchan` for qubes that never run an audio agent (`minimal-netvm`/`minimal-usbvm` sys-net and sys-usb, whonix-gateway), and sys-firewall runs pipewire + wireplumber | [lab] about 6 MB RSS (0.7 MB anon) and 0.55–0.65 wakeups/s per unconnected pacat; sys-firewall pipewire+wireplumber 38 MB RSS (8.4 MB anon) | Small: a few MB and under 1 wakeup/s per service qube | Skip audio for qubes with `minimal-*` services, or set `audiovm=''` for service qubes in salt | Reduces dom0 attack surface. Nothing is weakened. |
| 5–10 | Minor items: 5-second EOF poll timer; one `EVTCHNOP_status` hypercall per vchan check; 1 MiB record ring per qube; double resampling 48→44.1→48 kHz; legacy PulseAudio agent does not re-send its cork state on reconnect; one leaked timerfd | see below | negligible to small | see below | — |

## How it works today (source + lab)

- **Start-up.** `qvm-start-daemon` starts one `pacat-simple-vchan -l <xid> <name>` in dom0 (or the
  AudioVM) for every running qube whose `audiovm` is this domain and whose `audio` feature is not false.
  See `qubes-core-admin-client:qubesadmin/tools/qvm_start_daemon.py:802-829,856-877,925-930`. The
  daemon connects to dom0's PipeWire (pipewire-pulse) only after both vchans connect
  (`pacat-simple-vchan.c:1090-1142`).
- **Qube side.** The `pipewire-qubes` module (`pipewire/qubes-pw-module.c`) is loaded through
  `30_qubes.conf` into the stock `pipewire.service`, which `74-qubes-vm.preset` enables in every qube
  except those with the `minimal-netvm`/`minimal-usbvm` services
  (`qubes-core-agent-linux/vm-systemd/user/pipewire.service.d/40_minimal.conf`).
- **Two pw_stream driver nodes and two vchans per qube.**
  - `qubes-sink` (playback): 64 KiB ring, target fill 8 KiB, which is about 46 ms at 44.1 kHz S16
    stereo.
  - `qubes-source` (record): 1 MiB ring. This ring also carries the CORK/UNCORK and record start/stop
    commands.
  - The format is fixed at S16LE, 44.1 kHz, stereo on both sides (`qubes-pw-module.c:34,859-865`;
    `pacat-simple-vchan.c:79-83`).
- **Cork protocol.** When the qube sink pauses or suspends, the agent sends CORK (`:1058-1075`) and
  sends its initial state when the vchan connects (`:905-917`). pacat drains and then corks its dom0
  stream (`pacat-simple-vchan.c:486-500,293-344`), so dom0's sink can suspend.

### Measurements by state (one test qube `pb-audio-1`, fedora-44-xfce; dom0 sink = PipeWire "Dummy Output" null sink)

| State | Qube (pipewire / wireplumber / pipewire-pulse) | dom0 pacat for this qube | dom0 pipewire + pipewire-pulse |
|---|---|---|---|
| 1. No stream | 0.00 / 0.00 / not running, wakeups/s [lab, 60 s]. **Same on real hardware**: 0.00 wakeups/s over 60 s; 0.02 s + 0.09 s CPU over 8.1 days of uptime [hw]. Sink and source SUSPENDED. | 0.20 wakeups/s (the 5-second timer) | 0 (graph idle) |
| 2a. Stream open but corked (paused media) | 0.00 / 0.00 / 0.00 wakeups/s; sink stays SUSPENDED [lab] | 0.20/s | 0 |
| 2b/3. Uncorked stream (silence or real audio; same cost). Browser-like client, float32 48 kHz, default buffer attributes | pipewire 51, pipewire-pulse 54, client 37 wakeups/s; event-channel IRQs 14.6/s; qube graph 2048 frames at 48 kHz, resampled to 44.1 kHz (vchan write 7528 B = 1882 frames per cycle) [lab] | 37 wakeups/s, 101 reads and 730 writes per second | pipewire 94, pipewire-pulse 119 wakeups/s. dom0 graph at **1024 frames, 46.9 cycles/s** |
| 3. Recording, mic not attached (default) | **19 journal warnings/s** from `mod.qubes-audio` (251 "Underrun" + 130 "out of capture buffers" in 20 s, under lab overload); app receives silence [lab] | dom0 logs "Recording requested but not allowed" once; QubesDB `/audio-input-request/<vm>=1`; no record stream | unchanged |

dom0's graph cannot go below 1024 frames, either in the lab or on real hardware. In the lab, dom0's
DMI says `QEMU`, so PipeWire's built-in VM rules apply. On real hardware, Qubes ships
`qubes-core-admin-linux:system-config/10_pipewire-high-latency.conf`
(`default.clock.min-quantum = 1024`). The `-l` low-latency request from pacat (`node.latency
256/44100`, verified in a qube that has no VM rule) therefore does **not** raise dom0's cycle rate.
"Checked, no problem" below.

## Finding 1 — journal spam while recording without a microphone (qube side)

- **Code.** `qubes-gui-agent-linux:pipewire/qubes-pw-module.c`:
  - `:1235-1239` `capture_stream_process()` logs `pw_log_warn("Underrun: asked to read %u bytes, but
    only %d available")` every time the record vchan has less data than the cycle needs.
  - `:1196-1198` logs "out of capture buffers".
  - `:1302-1306` logs "Overrun" for playback.

  dom0 sends no data at all while the microphone is not attached (`pacat-simple-vchan.c:363`). In that
  case the qube produces one warning per graph cycle for as long as any application keeps a capture
  stream open. PipeWire logs warnings by default and journald's rate limit (10,000 per 30 s) is not
  reached.
- **Why it matters.** The microphone is detached by default in Qubes. Browser and Electron call apps
  (Meet, Jitsi, Teams, Zoom web, Discord, Signal) and tools such as Audacity (#9383) open the capture
  stream for the whole session, even when muted. The rate is one line per cycle:
  - 47/s at the default 1024-frame quantum
  - 94/s at the 512 frames typical for WebRTC
  - up to about 190/s at 256 frames
- **Evidence.**
  - [lab] 381 pipewire journal lines in 20 s while a 48 kHz record client ran: 251 "Underrun", 130
    "out of capture buffers" (the lab was saturated, so cycles were split between the two kinds). 993
    "Underrun" lines in total after about 1 min. dom0 logged "Recording requested but not allowed"
    once.
  - [bench] `audio/tests/test-xrun-log.c` builds the real module source with stub libvchan/QubesDB,
    wrapped `pw_stream_*` buffers and a counting `spa_log`, then runs the process callbacks 1000
    times per state.
    - Before the fix: `underrun_warnings=1000 nobuf_warnings=1000 overrun_warnings=1000` → FAIL.
    - After the fix: `1 / 1 / 1` → PASS.
    - Both built with `-Wall -Wextra -Werror -fsanitize=address,undefined`. The module also compiles
      with its own Makefile flags (`audio/tests/run-test-xrun-log.sh`).
  - [bench] journald costs **14 µs CPU per entry** (5,000 native-protocol entries on the AWS host,
    Xeon 6975P KVM guest).
- **Impact estimate.** About 0.7–2.7 ms/s of journald CPU plus PipeWire's own formatting, and roughly
  0.3–0.5 KB of journal per entry. That is about 50–300 MB/h written to the qube's root volume until
  journald rotates, which in turn becomes dom0 thin-pool writes, for every qube in a call with the mic
  detached. The volume also buries real errors. In the lab, journald also forwards to the console, so
  xenconsoled in dom0 does extra work too. That part is a lab artifact (see the brief).
- **Fix** (`audio/patches/qubes-gui-agent-linux/0001-pipewire-rate-limit-per-cycle-underrun-overrun-warni.patch`,
  52 lines). A tiny per-stream rate limiter logs the first message and then at most one message every
  10 s per stream and kind, with the number of suppressed messages. It runs on the real-time thread
  only and uses the existing `get_time_ns()`. Audio processing is unchanged.
- **Security.** Qube-side only; dom0 handling is unchanged (invariant 3). Recording stays disabled
  exactly as today: the dom0 gate in `send_rec_data()` is untouched and the app still receives
  silence. Logs still exist, as a summary with counts, so diagnosability is kept (invariant 4).
- **Regression risk.** Very low. Per-cycle detail is lost from logs, but counts remain.
- **Upstream.** QubesOS/qubes-issues#9383 shows these messages and treats them as expected. No issue
  covers their cost.

## Finding 2 — no minimum quantum in qubes, so low-latency apps wake the qube and dom0 about 4× more often

- **Code.** `qubes-gui-agent-linux:pipewire/30_qubes.conf:2-4` leaves `#default.clock.min-quantum`
  commented out.
  - PipeWire's own "running in a VM" rules (`default.clock.min-quantum = 1024`,
    `pulse.min.quantum = 1024/48000` in `pipewire.conf` and `pipewire-pulse.conf`) are triggered only
    by DMI vendor strings (PipeWire 1.2.8 `spa/plugins/support/cpu.c:125-173`).
  - PVH qubes have **no `/sys/class/dmi`** [hw: disp4869; lab: pb-audio-1].
  - dom0 has the same blind spot, and Qubes fixed it there with `10_pipewire-high-latency.conf`
    ("PipeWire doesn't realize it is running in a VM … xruns due to Xen descheduling dom0").
  - Qubes are just as much Xen-scheduled VMs.
- **What happens.** A client asking for about 5 ms latency gets a 256-frame qube graph, about 172–187
  cycles/s.
  - Each cycle the agent writes to the playback vchan.
  - pacat in dom0 has re-armed the write notification (`libvchan_data_ready()` in
    `process_playback_data()`, `pacat-simple-vchan.c:215`), so **every qube write wakes pacat**, even
    though dom0's own graph only needs data every 21.3 ms (1024 frames).
  - The latency gained is small. The agent keeps about 46 ms in the vchan (target fill 8 KiB,
    `qubes-pw-module.c:1713-1731`), and dom0 adds at least 21 ms of quantum plus about 17 ms of
    tlength. So 256 instead of 1024 frames in the qube saves at most about 16 ms out of roughly 90 ms
    or more.
- **Evidence.**
  - [lab] Same client in the qube (`pacat --latency=4096`, i.e. the 5.8 ms request), dom0 pacat
    `/proc/PID/io` over 10 s:
    - stock qube config: 217 and 194 context switches/s, 172 and 156 event-channel IRQs/s, 2691 and
      2368 writes/s, 487 and 433 reads/s
    - qube with a `default.clock.min-quantum = 1024` drop-in: **61 context switches/s, 38 IRQs/s,
      917 writes/s, 148 reads/s**
  - [lab] Qube PipeWire data loop: 330 wakeups/s (385 reads/s) at a 256-frame graph vs 122/s (134/s)
    at 1024 frames (`node.latency` 256/44100 vs 1166/44100).
- **Impact estimate.** During calls, games and WebAudio, about 200 fewer wakeups/s in the qube and
  about 130–150 fewer in dom0 per such qube. That is roughly 2–8 ms/s of CPU on real hardware and
  better C-state residency on laptops. This is an estimate; the lab only shows counts.
- **Fix** (`0002-pipewire-use-a-minimum-quantum-of-1024-in-qubes.patch`). Set
  `default.clock.min-quantum = 1024` in `30_qubes.conf`, the value dom0 and PipeWire's own VM rule
  already use. Users can lower it in `~/.config/pipewire`. An alternative is to teach PipeWire to
  detect Xen (`/sys/hypervisor/type`) upstream.
- **Security.** Qube-side configuration only. dom0 is unchanged and already must accept any write
  pattern from a compromised qube.
- **Regression risk: medium, needs real-hardware testing.**
  - Up to 16 ms more latency for apps that request less than 21 ms.
  - qubes-gui-agent-linux#199 removed an earlier `min = max = 512` plus `rate = 44100` setting because
    it broke Firefox WebRTC (#8415). This proposal sets only a minimum, as in any VM that PipeWire
    detects, but Firefox and Chromium WebRTC must be retested before merging.
- **Upstream.** #8415, gui-agent PR #199, and #10063 (stuttering; min-quantum discussed). No issue
  covers the CPU cost.

## Finding 3 — dom0 audio daemon: GLib main-loop adapter costs 10–20 `write()` calls per event

- **Code.**
  - `qubes-gui-daemon:pulse/pacat-simple-vchan.c:65,1279-1293,1330` runs libpulse through
    `pa_glib_mainloop` on a `GMainLoop`.
  - The adapter is a single GSource with `can_recurse = FALSE` (PulseAudio 17
    `src/pulse/glib-mainloop.c:638`) and one poll fd per I/O event (`:241`). pacat has the two vchan
    event channels, the QubesDB watch socket and the PulseAudio socket.
  - In GLib 2.82.5, `g_main_dispatch()` calls `block_source()` and `unblock_source()` around a
    non-recursive source's dispatch (`gmain.c:3336,3379`). These remove and re-add every poll fd
    (`:3233-3290`), and each add or remove calls `g_wakeup_signal()`, which writes 8 bytes to an
    eventfd (`:4729-4731,4792-4793`). The next `poll()` then returns at once, giving an extra loop
    iteration.
- **Evidence.**
  - [lab] dom0 pacat during playback:
    - average write size 7.7–7.9 B (`wchar/syscw`), i.e. eventfd writes
    - about 10–15 writes per dispatch (each vchan event or PulseAudio request)
    - 730 writes/s with a default-attribute 48 kHz client (2048-frame qube quantum); 2368–2691 with a
      5.8 ms client; 917 with that client plus finding 2's fix
    - at idle, 8 writes per 5-second timer tick
  - [bench] `audio/tests/loopbench.c`: 5 pa_io_events, 2000 events from a helper thread, main-thread
    `/proc/thread-self/io`:

    | Loop | Reads/event | Writes/event | Writes/event with a defer event (one per sent packet, as in `pa_stream_write`) |
    |---|---|---|---|
    | GLib adapter | 2 | **10** | **20** |
    | libpulse `pa_mainloop` | 2 | **0** | **1** |
- **Impact.** Every qube that plays audio costs dom0 about 730–2700 tiny system calls per second plus
  about 2× main-loop iterations. On a real PV dom0 that is about 0.4–4 ms/s of CPU per playing qube.
  Small but pure waste. It also applies in sys-audio.
- **Fix** (`audio/patches/qubes-gui-daemon/0001-pacat-simple-vchan-use-libpulse-s-main-loop-instead-.patch`,
  +20/−15). Use `pa_mainloop_new/run/quit/free` and drop `-lpulse-mainloop-glib`; GLib is kept for
  `GMutex`. The patch also clears the loop pointer after free, because the `goto main` reconnect path
  could otherwise double-free if mainloop creation failed. A side effect: a `quit()` that happens
  before the loop starts is now honoured, where `g_main_loop_run` ignored it. Verified: compiles before
  and after with the package's `-Werror` flags; no `g_main`/`pa_glib` symbols remain. **Not yet tested
  functionally.** It needs a run on real Qubes covering playback, reconnect after a pipewire-pulse
  restart, enabling and disabling the mic through QubesDB, qube shutdown, and sys-audio.
- **Security.** Only the internal event loop of a dom0 daemon changes. Every vchan read, length check
  and libpulse call on untrusted qube data stays the same. There is no new parsing, mapping, privilege
  or channel, and recording permission handling is unchanged (invariant 1).
- **Regression risk.** Low to medium (event-loop swap in the reconnect loop). Needs the functional
  test above.
- **Upstream.** No existing issue found.

## Finding 4 and minor items

4. **Audio daemons and stacks for service qubes that never play sound.**
   - [lab] dom0 runs `pacat-simple-vchan` for sys-net and sys-usb (no PipeWire because of
     `minimal-netvm`/`minimal-usbvm`) and for whonix-gateway. They wait forever, at about 6 MB RSS
     (0.7 MB anon) and 0.55–0.65 wakeups/s each from xenstore watch threads.
   - sys-firewall (not "minimal") runs pipewire (11.5 MB RSS, 2.7 MB anon) and wireplumber (26.9 MB
     RSS, 5.7 MB anon), and keeps a connected, corked dom0 stream.
   - Fix options:
     - In `start_audio()` (`qvm_start_daemon.py:856-877`), skip qubes with the `minimal-netvm` or
       `minimal-usbvm` service.
     - In salt (`qvm/sys-firewall.sls`, sys-net, sys-usb, sys-whonix), set `audiovm: ''` or the
       `audio` feature to false.
   - Security: fewer dom0 processes attached to network-facing qubes. A small attack-surface
     reduction; nothing is weakened.
   - Risk: users who really play sound from a service qube must re-enable it.
5. **pacat 5-second EOF poll timer** (`pacat-simple-vchan.c:892-908,1291-1297`): 0.2 wakeups/s per
   qube [lab], plus 8 eventfd writes per tick from finding 3. It is redundant with `qvm-start-daemon`
   killing pacat on domain stop, but it is a cheap safety net. Not worth changing.
6. **`libvchan_is_open()` makes an `EVTCHNOP_status` hypercall on every call**
   (`qubes-core-vchan-xen:vchan/io.c:249-277`).
   - The PipeWire module calls it 2–3 times per playback cycle on its real-time thread
     (`qubes-pw-module.c:900,1005,1272`); pacat calls it once per vchan event
     (`pacat-simple-vchan.c:428`).
   - About 1–2 µs each on hardware, so negligible. Finding 2 reduces the count anyway.
7. **Record ring is 1 MiB per audio qube** (`qubes-pw-module.c:1690`, `30_qubes.conf:12`): 256
   granted pages per qube, mapped by dom0 pacat, against an 8 KiB target fill. The size is deliberate:
   it keeps pacat's blocking record writes from stalling. About 1 MiB per qube; left as is.
8. **Double resampling.**
   - The qube graph runs at 48 kHz (the server's default spec is float32 48 kHz); the agent node is
     fixed at 44.1 kHz S16 ([lab] 7528-byte writes = 2048 frames at 48 kHz → 1882 at 44.1 kHz).
   - dom0 resamples back to 48 kHz (pacat stream `node.rate 1/44100`, dom0 sink 48 kHz).
   - The CPU cost was not isolated (expected small). Fixing it needs a format negotiation in the
     agent ↔ daemon protocol, which is out of scope for a minimal fix. See qubes-issues#7521.
9. **Legacy PulseAudio agent** (`pulse/module-vchan-sink.c:157-175,516-546`) sends CORK/UNCORK only
   on sink state changes, unlike the PipeWire agent (`qubes-pw-module.c:905-917`). After a daemon
   reconnect while the qube's sink is suspended, the dom0 stream could stay uncorked, which would keep
   dom0's sink awake. [src] only; unverified; affects only templates still using `pulseaudio-qubes`.
10. **Code hygiene.** `add_timeout_cb()` creates a third timerfd that is never used or closed
    (`qubes-pw-module.c:587-592`): one fd per module load, no performance effect.

**Observation, not a finding:** with `-l`, pacat asks for tlength 4096 B (`pacat-simple-vchan.c:84-90`).
That is smaller than one dom0 quantum (1024 frames at 48 kHz ≈ 3763 B at 44.1 kHz), so it cannot
reduce latency and leaves less than one quantum of headroom. pipewire-pulse adjusts the buffer later
("Stream buffer attributes changed" is logged 93 times in dom0 `.xsession-errors`). In the overloaded
lab, pacat logged many "Stream started"/"Stream underrun" pairs (for example 26 pairs in 40 s) at
`verbose=1` (`:93,608-627`). A larger `-t` (for example 8192) might reduce glitches without changing CPU. This is
**unverified on calm or real hardware**, so it is only a lead.

## Checked, no problem found

- **Idle cost (state 1).** The qube audio stack is completely quiet: 0.00 wakeups/s for pipewire and
  wireplumber over 60 s on real hardware and in the lab, and 0.1 s CPU over 8 days on hardware. dom0
  spends 0.2 wakeups/s per qube; dom0 pipewire is idle.
- **Corked streams (state 2a) are free.** The qube sink stays SUSPENDED, the qube processes show zero
  wakeups, and dom0 shows only the 0.2/s timer. Paused media in browsers therefore costs nothing.
- **No sink that never suspends.**
  - The PipeWire agent sends CORK when its node pauses and sends its state on (re)connect.
  - pacat drains and then corks (log: "Cork requested and playback vchan empty … Corking playback
    stream" within about 50 ms).
  - dom0 PipeWire goes back to 0 wakeups after a stream ends (lab, several runs).
- **No continuous silence over the vchan when idle.** Silence is sent only while an uncorked stream
  exists (states 2b and 3), which is inherent. An app that keeps an uncorked silent stream pays the
  full playback cost (dom0: about 94 + 119 + 37 wakeups/s for pipewire, pipewire-pulse and pacat at
  the 1024-frame quantum). Detecting silence in the agent would change behaviour and add resume
  latency, so I do not propose it.
- **dom0 graph rate.** The dom0 graph never goes below 1024 frames (46.9 cycles/s) thanks to
  `10_pipewire-high-latency.conf`. pacat's `-l` does not raise dom0's wakeup rate.
- **No busy loops on vchan events.** Each event is acknowledged once with `libvchan_wait`.
  Notifications are requested only through `data_ready`/`buffer_space`.
- **Recording permission (security check).**
  - With the mic detached, dom0 never creates a record stream; it logs "Recording requested but not
    allowed" and sets `/audio-input-request/<vm>=1`.
  - The qube gets silence.
  - None of the proposed changes touch this path.
- **Start-up cost of the qube audio stack** on hardware is about 0.1 s CPU, and its memory is mostly
  file-backed. WirePlumber also loads the libcamera and bluez monitors in every qube; that costs
  little on hardware, so it is not pursued.

## Lab notes, caveats, artifacts

- **Test qube.** `pb-audio-1` (fedora-44-xfce, 400/1500 MB) was created at 00:24 UTC and removed at
  about 01:55 UTC; its dom0 pacat and pidfile are gone. I made no installs and no dom0 config changes.
  Scripts I copied to dom0 `/tmp` are deleted.
- **Audio activity windows** that other reviewers' dom0 measurements may include: 00:28–00:34,
  00:41–00:44, 00:56–00:59, 01:05–01:07, 01:13–01:19, 01:22–01:31 and 01:33–01:52 UTC. These caused
  short-lived activity in dom0 pipewire, pipewire-pulse and pacat. In the qube, the min-quantum test
  used a drop-in under `~/.config` (since removed) and restarted the qube's own PipeWire.
- **Lab artifacts to account for.**
  - The lab dom0 DMI is QEMU, so PipeWire VM rules are active there. On hardware, only Qubes'
    `min-quantum 1024` applies (same graph rate).
  - In the lab, journald forwards to the console.
  - The shared lab was saturated during most windows, which causes xruns and the underrun/overrun log
    lines. Counts and ratios are reliable; CPU % is not.
- **Files** under `aws:/srv/qubes-lab/runs/perf-broad-20261208/audio/`:
  - `results/`: raw profiles, the record test, I/O counters and real-hardware notes
  - `scripts/`: the /proc thread profiler `threadprof.py`, the libpulse stream holder `pacork.py`, and
    test drivers
  - `tests/`: `test-xrun-log.c` plus `run-test-xrun-log.sh` (before/after unit test), `loopbench.c`
  - `patches/qubes-gui-agent-linux/0001,0002`, `patches/qubes-gui-daemon/0001`
- No PRs or issues were opened.
