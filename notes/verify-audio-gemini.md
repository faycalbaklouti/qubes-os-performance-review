# Adversarial Verification Report — Area: `audio` (Verifier: `gemini`)

Date: 2026-12-08
Report reviewed: `/srv/qubes-lab/runs/perf-broad-20261208/notes/audio.md`
Artifacts & sources checked:
- Patches & tests under `/srv/qubes-lab/runs/perf-broad-20261208/audio/{patches,tests,scripts,results}/`
- Upstream Qubes repos in `/srv/qubes-lab/runs/perf-broad-20261208/src/`:
  - `qubes-gui-agent-linux` (`2ff799ab8542`): `pipewire/qubes-pw-module.c`, `pipewire/30_qubes.conf`, `pulse/module-vchan-sink.c`, `Makefile`
  - `qubes-gui-daemon` (`4d8c2519ec70`): `pulse/pacat-simple-vchan.{c,h}`, `pulse/Makefile`, `qubesguidaemon/mic.py`
  - `qubes-core-admin-client` (`9bd168a`): `qubesadmin/tools/qvm_start_daemon.py`
  - `qubes-core-admin-linux` (`a2ff2c3`): `system-config/10_pipewire-high-latency.conf`
  - `qubes-core-agent-linux`: `vm-systemd/user/pipewire.service.d/40_minimal.conf`
  - `qubes-core-vchan-xen` (`6a629c8`): `vchan/io.c`, `vchan/init.c`
  - `qubes-mgmt-salt-dom0-virtual-machines`: `qvm/sys-audio.sls`, `qvm/sys-firewall.sls`, `qvm/sys-net.sls`, `qvm/sys-usb.sls`
- Upstream external sources:
  - GLib 2.82.5 `glib/gmain.c` and `glib/gwakeup.c`
  - PulseAudio 17.0 `src/pulse/glib-mainloop.c`, `src/pulse/mainloop.c`, `src/pulse/mainloop-signal.c`
  - PipeWire 1.2.8 & 1.6.12 `spa/plugins/support/cpu.c`, `spa/plugins/support/cpu-x86.c`, `src/pipewire/context.c`, `src/modules/module-protocol-pulse/pulse-server.c`, and real-hardware `/usr/share/pipewire/{pipewire,pipewire-pulse}.conf`
- Real-hardware read-only `/proc` & `/sys` checks on `disp4869` (Fedora 44 DispVM, 8.23 days uptime)
- Re-executed `audio/tests/run-test-xrun-log.sh`, `audio/tests/loopbench.c`, and pre/post `-Wall -Wextra -Werror` builds of `pacat-simple-vchan` on AWS.

---

## Summary Verdict Table

| Item | Claim in `audio.md` | Verdict | Key Reasons / Required Corrections |
|---|---|---|---|
| **Finding 1** | Qube PipeWire module logs per-cycle warnings while recording without a mic (plus playback overrun / out of capture buffers); rate-limit to 1/10 s (`0001-pipewire-rate-limit-*.patch`) | **CONFIRMED-WITH-CORRECTIONS** | Bug, reachability, persistent `/var/log/journal` CoW writes, and pre-fail/post-pass ASan+UBSan build/test all verified. Dom0 `/audio-input-request/<vm>` security signal is untouched. **Corrections:** (1) `test-xrun-log.c` runs in `<1 ms` and never tests 10 s window expiry (a permanent-mute bug would also pass); (2) `xrun_log`/`nobuf_log` are not reset on stream stop/pause, hiding separate `<10 s` recording attempts in intra-qube logs; (3) first occurrence logs `(0 similar messages suppressed)`. |
| **Finding 2** | No PipeWire `min-quantum` in qubes; PVH lacks DMI; set `default.clock.min-quantum = 1024` in `30_qubes.conf` (`0002-pipewire-use-a-minimum-quantum-*.patch`) | **DOWNGRADED** | Root cause on PVH is real (`/sys/class/dmi` absent on PVH, though present on Xen **HVM** qubes via `"Xen"` SMBIOS). **Downgraded because:** (1) Patch 2 omits `pulse.min.quantum = 1024/48000` in `pipewire-pulse.conf.d/` (which PipeWire's own VM rule sets), leaving `pipewire-pulse` at `minreq=1024 B` / `tlength=3072 B` and still waking qube `pipewire-pulse`+`pipewire` ~282–345/s; (2) `30_qubes.conf` allows `44100` Hz, and at `current_rate=44100` PipeWire scales `1024 * 44100 / 48000 = 940` then `flp2(940) = 512` frames (`86.1` cycles/s, **not** 1024!); (3) report cites `latq.txt` (`330 -> 122/s`, unpatched client `--latency=16384`) while discarding `latq2.txt` (actual `min-quantum=1024` run showing `86.15/s` & `627/s` qube wakeups); (4) `force-quantum` (`PIPEWIRE_QUANTUM`/JACK) overrides `min-quantum`; (5) full-duplex WebRTC latency cost is **+32 ms** round-trip (+16 ms capture + +16 ms playback), not +16 ms. |
| **Finding 3** | Dom0 `pacat-simple-vchan` uses `pa_glib_mainloop` (non-recursive `GSource`), causing 10–20 `write()` calls/event; switch to `pa_mainloop` (`qubes-gui-daemon/0001-*.patch`) | **CONFIRMED-WITH-CORRECTIONS** | GLib `block_source`/`unblock_source` -> `g_wakeup_signal()` eventfd spam verified in GLib 2.82.5 `gmain.c` + PA 17.0 `glib-mainloop.c`. Zero other GLib loop dependencies exist (`nm -u` shows only `g_mutex_*`); untrusted vchan reads, back-pressure, and QubesDB mic gating are unchanged. **Corrections:** (1) a connected `pacat` has **4** `pa_io_event` FDs (`play_ctrl_event`/`rec_ctrl_event` are freed on connect at `:1109,1136`), so actual overhead is **8** (or **16** with defer) eventfd writes/event (`loopbench.c` used `NFD=5` -> 10/20); (2) `pa_mainloop` batch-dispatches all ready FDs per `ppoll()` instead of 1 per `poll()`, and pre-existing dangling event pointers in `goto main:` / `pulseaudio_reconnect()` remain unverified functionally. |
| **Finding 4** | Unneeded dom0 `pacat` for `sys-net`/`sys-usb`/`sys-whonix` and `pipewire`+`wireplumber` in `sys-firewall` | **CONFIRMED-WITH-CORRECTIONS** | Waste is real (~6 MB RSS/qube in dom0, ~38 MB RSS in `sys-firewall`). **Corrections:** (1) **Regression in Fix Option 1:** patching `start_audio()` misses `on_domain_start()` (`:923-931`), AND in `sys-audio`, `50-sys-audio.policy` (`qvm/sys-audio.sls:58-59`) denies `admin.vm.feature.CheckWithTemplate +service.minimal-*`, which would raise `QubesDaemonAccessError` and **break audio startup for all qubes in `sys-audio`**; (2) **Fix Option 2** (`audiovm=''` / `audio=false`) stops dom0 `pacat` and vchan allocation, **but does NOT stop `pipewire`+`wireplumber` (38 MB RSS) in `sys-firewall`** because `40_minimal.conf` only checks `minimal-{netvm,usbvm}`; (3) `0.55–0.65` wakeups/s on unconnected `pacat` happens only during xenstore domain churn (`0.20/s` quiet in `s2a-corked`). |
| **Items 5–8, 10** | 5s EOF timer; `EVTCHNOP_status` hypercall in `libvchan_is_open`; 1 MiB record ring; double resampling; leaked 3rd `timerfd` in `add_timeout_cb` | **CONFIRMED** | All cited lines (`pacat-simple-vchan.c:892-908,1291-1297`; `vchan/io.c:249-277`; `qubes-pw-module.c:587-592,900,1005,1272,1690`; `30_qubes.conf:12`) verified. Minor note on #8: double resampling `48->44.1->48 kHz` applies to 48 kHz streams; pure 44.1 kHz streams switch the qube clock to 44.1 kHz. |
| **Item 9** | Legacy PulseAudio agent (`module-vchan-sink.c`) fails to re-send cork state on daemon reconnect | **CONFIRMED-WITH-CORRECTIONS** | `module-vchan-sink.c:157-175,516-546` verified. **Correction:** Across an in-process vchan reconnect (`goto main;` at `pacat-simple-vchan.c:1397`), `u.play_corked` is preserved (`memset` is at `:1178` before `main:`) and re-applied at `:572`. It stays uncorked only when `pacat-simple-vchan` starts as a **fresh process** while the legacy qube sink is already `PA_SINK_SUSPENDED`. |
| **Lead / Obs.** | `pacat -l` requests `tlength = 4096 B`, "smaller than one dom0 quantum (≈ 3763 B)" | **CONFIRMED-WITH-CORRECTIONS** | Arithmetic slip in prose: `4096 B > 3763 B`; the actual negotiated `tlength` becomes **`3072 B` (`< 3763 B`)** (`record-io-realhw-extra.txt:24`) because `pacat` sets `PA_STREAM_ADJUST_LATENCY` (`:777`) and `pipewire-pulse` (`pulse-server.c:489-490`) subtracts `minreq` (`1024 B`). |
| **Idle & Corked ("No problem")** | Idle and corked streams cost 0 wakeups/s in qube (`Paused media in browsers therefore costs nothing`) and 0.2/s in dom0 | **CONFIRMED-WITH-CORRECTIONS** | Qube idle/corked zero-wakeup behaviour confirmed in code (`set_timeout(stream, 0)` at `qubes-pw-module.c:650,1037`) and on real hardware `disp4869` (`0.02 s` + `0.10 s` CPU and `1+1` IRQs over 8.23 days). **Corrections:** (1) `pacork.py corked` only tested `START_CORKED`, and Chromium/WebAudio do **not** cork immediately on pause (Chromium delays several seconds; WebAudio/muted WebRTC stay uncorked at full ~350 wakeup/s cost); (2) `pb-audio-s1-idle.txt:38-39` actually had `3.55` & `2.55` wakeups/s in dom0 `pipewire`/`pipewire-pulse` (vs `0` claimed in table; `s2a-corked` did measure `0.00`); (3) dom0's 0.2/s idle tick also costs 8 eventfd writes + 1 hypercall + 2 `poll()`s per tick pre-Finding 3. |

---

## Detailed Adversarial Analysis

### 1. Special Check (1) & Finding 3: `pacat-simple-vchan` switch from GLib main loop to `pa_mainloop`

#### a. Does `pacat-simple-vchan` rely on GLib for anything else?
Checked every file in `src/qubes-gui-daemon/pulse/` and symbol table (`nm -u`) of `pacat-simple-vchan.o` after applying `patches/qubes-gui-daemon/0001-pacat-simple-vchan-use-libpulse-s-main-loop-instead-.patch`:
- **Vchan FDs & async xenstore connect watches:** Registered exclusively through `u->mainloop_api->io_new()` (`pacat-simple-vchan.c:565-566, 802-803, 1299-1300, 1306-1307`), **never** via `GSource` or `GIOChannel`.
- **QubesDB watch & mic-allowed control channel:** `setup_control()` (`:973-1058`) obtains `socket_fd = qdb_watch_fd(u->watch_qdb)` and registers it via `u->mainloop_api->io_new(..., control_socket_callback, u)` (`:1026-1027`).
- **Timers:** `check_vchan_eof_timer` (`:892-908, 1291-1297`) uses `u.mainloop_api->time_new()` and `a->time_restart()`.
- **Signal handling:** `pa_signal_init()` is never called; `pa_signal_done()` at `:1387` (`PulseAudio 17.0 src/pulse/mainloop-signal.c:139-152`) checks `while (signals)` and `if (io_event)` (both `NULL`) and closes `signal_pipe` (`{-1, -1}`), so it is a safe no-op under both loops. No `g_unix_signal_add` exists.
- **D-Bus:** Removed years ago (`debian/changelog:630`: *"pulse: replace dbus control with QubesDB + local socket"*). No D-Bus code or linkage exists in `pacat-simple-vchan`.
- **Remaining GLib usage:** Only `GMutex prop_mutex` (`g_mutex_init/lock/unlock/clear`), verified via `nm -u post.o`:
  ```
  U g_mutex_clear
  U g_mutex_init
  U g_mutex_lock
  U g_mutex_unlock
  U pa_mainloop_free
  U pa_mainloop_get_api
  U pa_mainloop_new
  U pa_mainloop_quit
  U pa_mainloop_run
  ```
  `Makefile` keeps `$(GLIBCFLAGS)` and `$(GLIBLIBS)` and drops only `-lpulse-mainloop-glib` (which is not referenced anywhere else in `qubes-gui-daemon`).

#### b. Is "10–20 eventfd writes per event" real GLib/libpulse behaviour?
**Yes — the mechanism is 100% real, with an off-by-one in `loopbench.c`'s FD count (`8–16` eventfd writes in real connected `pacat`, `10–20` in `loopbench.c`):**
- In PulseAudio 17.0 `src/pulse/glib-mainloop.c:638`, `pa_glib_mainloop_new()` marks its `GSource` non-recursive:
  ```c
  g_source_attach(&g->source, g->context);
  g_source_set_can_recurse(&g->source, FALSE);
  ```
  and `glib_io_new()` (`:241`) attaches every `pa_io_event` directly to that single `GSource` via `g_source_add_poll(&g->source, &e->poll_fd)`.
- In GLib 2.82.5 `glib/gmain.c:3335-3336, 3378-3379`, `g_main_dispatch()` wraps every dispatch of a `!G_SOURCE_CAN_RECURSE` source in `block_source(source)` (`:3233-3263`) and `unblock_source(source)` (`:3267-3295`), which loop over `source->poll_fds` calling `g_main_context_remove_poll_unlocked()` and `g_main_context_add_poll_unlocked()`.
- Both functions (`gmain.c:4730-4731` and `:4793`) unconditionally call `g_wakeup_signal(context->wakeup)`, which (`glib/gwakeup.c:249-258`) executes an 8-byte `write(wakeup->fds[0], &one, sizeof one)` syscall on the `eventfd` for **every removed FD and every re-added FD** (`2 * N` `write(2)` calls per dispatch), and leaves the `eventfd` counter non-zero after `g_main_dispatch()` so the next `poll()` wakes immediately for a wasted iteration + `read(eventfd)`.
- When an event also enables a `pa_defer_event` (e.g. `pa_pstream` queuing a packet on `pa_stream_write`), `dispatch_func()` (`glib-mainloop.c:542-556`) dispatches only one event per `GSource` dispatch, triggering a second `block_source`/`unblock_source` cycle (`4 * N` eventfd writes).
- **Arithmetic correction (`N = 4`, not `5`):** During async startup, `pacat` registers `control_socket_event` (`:1026`), `play_ctrl_event` (`:1299`), and `rec_ctrl_event` (`:1306`) (3 FDs). Once both vchans connect, `vchan_play_async_connect` (`:1109`) and `vchan_rec_async_connect` (`:1136`) call `io_free()` on `play_ctrl_event` and `rec_ctrl_event`, after which `pacat` has **4** `pa_io_event` FDs: `control_socket_event`, the libpulse UNIX socket, `rec_stdio_event` (`:802`), and `play_stdio_event` (`:565`). Thus a connected `pacat` performs **`2 * 4 = 8` eventfd writes** per simple dispatch (matching `record-io-realhw-extra.txt:21`: `"16 write syscalls / 128 bytes in 10 s (8-byte writes; 8 per 5-s timer tick)"`) and **`16` eventfd writes** (+ 1 UNIX socket `sendmsg`/`write`) when sending a PA packet. `loopbench.c` set `#define NFD 5` (despite listing only the 4 real FDs in its header comment), yielding `10.00` and `20.00` writes/event when re-run on AWS (`0.00` and `1.00` for `pa_mainloop`).

#### c. Security, back-pressure, recording-permission enforcement, and reconnect edge cases
- **Untrusted vchan parsing/validation & back-pressure:** `process_playback_data()` (`:208-274`) and `vchan_rec_callback()` (`:438-517`) are untouched. Playback reads remain bounded by `min(libvchan_data_ready, pa_stream_writable_size)` (`:231, 435`); when dom0's stream buffer is full, 0 bytes are read from `play_ctrl` and the qube's 64 KiB ring back-pressures normally. Furthermore, eliminating 8–16 dom0 syscalls per event **reduces** CPU amplification if a malicious qube spams vchan notifications.
- **Mic-permission enforcement:** `send_rec_data()` (`:363`: `if (!u->rec_allowed || u->rec_stream_connect_in_progress) return;`), `vchan_rec_callback()` (`:461-485`), and `control_socket_callback()` (`:936-971`) are unchanged. Both `pa_glib_mainloop` (`glib-mainloop.c:239`) and `pa_mainloop` (`mainloop.c`) store `io_events` with `PA_LLIST_PREPEND`.
- **Behavioral differences & pre-existing reconnect bugs requiring live test:**
  1. `pa_mainloop`'s `dispatch_pollfds()` (`mainloop.c:657-683`) dispatches **all** ready FDs returned by a single `ppoll()` (aborting immediately on `if (k <= 0 || m->quit) break;` at `:667`), whereas `pa_glib_mainloop` (`glib-mainloop.c:579-584`) returned after dispatching **1** ready FD and re-polled.
  2. `pa_mainloop_run(m, NULL)` returns `1` on `pa_mainloop_quit()` (`mainloop.c:966-967`) and `-1` only on `poll()` error, so the patch's `if (pa_mainloop_run(m, NULL) < 0)` check (`pacat-simple-vchan.c:1330`) handles normal `quit(&u, ret)` exits cleanly.
  3. On the `goto main;` reconnect loop (`:1332-1398`), Patch 3 clears `m = NULL; u.loop = NULL;`, fixing a potential double-free if `pa_mainloop_new()` failed on reconnect, **but** pre-existing cleanup code still leaves `time_event`, `u.control_socket_event` (`control_cleanup` at `:1060-1076`), and `u.play_stdio_event` (`:531`) non-NULL after freeing them, and `pulseaudio_reconnect()` (`:125-156`) unrefs `u->play_stream` without freeing `u->play_stdio_event`. The report honestly states Patch 3 has not yet been functionally tested on live Qubes; testing reconnects (`pipewire-pulse` restart + qube reboot + QubesDB mic toggle) is essential.

---

### 2. Special Check (2) & Finding 2: `default.clock.min-quantum = 1024` in `pipewire/30_qubes.conf`

#### a. Does PipeWire's VM detection really fail on PVH, and what does PipeWire do for VMs it detects?
- **VM detection (`spa/plugins/support/cpu.c` & `cpu-x86.c`):** Confirmed in PipeWire 1.2.8 (`cpu.c:125-174`) and 1.6.12 (`cpu.c:131-180`): `impl_cpu_get_vm_type()` checks **only** `/sys/class/dmi/id/{product_name,sys_vendor,board_vendor,bios_vendor}`. `cpu-x86.c` never checks the CPUID hypervisor bit or `/sys/hypervisor/type`.
  - On **PVH qubes** (verified on real-hardware `disp4869`), `/sys/class/dmi` does not exist, so `cpu.vm.name` is `null` and VM rules do not fire.
  - **Omission in report (HVM qubes):** Xen `hvmloader` populates SMBIOS DMI with `"Xen"`, which matches `{ "Xen", SPA_CPU_VM_XEN }` (`cpu.c:149`/`155`). Thus **HVM qubes** already trigger PipeWire's VM rules; only PVH qubes (and bare-metal PV dom0, which sees physical OEM DMI and uses `10_pipewire-high-latency.conf`) miss them.
- **Critical mismatch between PipeWire's VM rules and Patch 2:**
  When PipeWire detects a VM (`cpu.vm.name = !null`), it applies **two** configuration rules (verified directly in `/usr/share/pipewire/` on `disp4869`):
  1. `/usr/share/pipewire/pipewire.conf:60-69`: `default.clock.min-quantum = 1024`
  2. `/usr/share/pipewire/pipewire-pulse.conf:126-135`: `pulse.min.quantum = 1024/48000`
  Patch 2 (`0002-pipewire-use-a-minimum-quantum-of-1024-in-qubes.patch`) only sets `default.clock.min-quantum = 1024` in `pipewire/30_qubes.conf`, which installs solely to `/usr/share/pipewire/pipewire.conf.d/30_qubes.conf` (`qubes-gui-agent-linux/Makefile:145-146`) and is **not read by `pipewire-pulse`**.
  - Without `pulse.min.quantum = 1024/48000` in `pipewire-pulse.conf.d/`, `module-protocol-pulse` (`pulse-server.c:427-525`) leaves `s->min_quantum = 256/48000`. For a low-latency PulseAudio client (Firefox, games, `pacat --latency=4096`), `fix_playback_buffer_attr()` still negotiates `minreq = 1024 B` (256 frames) and `tlength = 3072 B` (**smaller than one 1024-frame S16LE quantum of 4096 B**) and sets `node.latency = "256/44100"`. As a result, the client continues feeding `minreq`-sized chunks ~172–187 times/s to `pipewire-pulse`, keeping qube-side `pipewire-pulse` + `pipewire` wakeup rates high even when the graph driver clock is clamped.

#### b. Is `min-quantum = 1024` honoured when an app requests a smaller quantum?
Checked `pw_context_recalc_graph()` in PipeWire 1.6.12 `src/pipewire/context.c:1234-1249, 1587-1603, 1725-1758`:
1. **Silent drop from 1024 to 512 frames at 44.1 kHz (`30_qubes.conf` interaction bug!):**
   Unlike dom0 (`allowed-rates = [ 48000 ]`), `30_qubes.conf:7` sets `default.clock.allowed-rates = [ 44100 48000 ]`, and `qubes-sink`/`qubes-source` run at `44100` Hz. Whenever a 44.1 kHz stream causes the qube graph to select `current_rate = 44100` (including the reviewer's own test command `pacat --latency=4096 --rate=44100` in `scripts/minq.sh` and `scripts/latq2.sh`!), `context.c:1725-1730` scales `min-quantum` from `node_rate_quantum` (`48000`):
   ```c
   node_min_quantum = SPA_SCALE32(node_min_quantum, current_rate, node_rate_quantum);
   // SPA_SCALE32(1024, 44100, 48000) = 940
   ```
   and `context.c:1753-1757` clamps `target_quantum` (`256 -> 940`) and then rounds **down** to a power of two (`clock.power-of-two-quantum` defaults to `true`):
   ```c
   if (settings->clock_power_of_two_quantum && !force_quantum)
       target_quantum = flp2(target_quantum); // flp2(940) = 512!
   ```
   Thus at 44.1 kHz, `default.clock.min-quantum = 1024` actually yields a **512-frame quantum (`44100 / 512 = 86.13` cycles/s, 11.6 ms)**, not 1024 frames!
2. **Evidence discrepancy (`latq.txt` vs discarded `latq2.txt` and saturated `minq2.txt`):**
   - `results/latq2.txt` (which actually applied `min-quantum = 1024` with `pacat --latency=4096 --rate=44100`, and was stamped `# DISCARDED` by the author) directly exhibits **both** bugs above: `node.latency` stayed `"256/44100"`, `pipewire-pulse` `data-loop.0` woke at **`86.15/s`** (`44100 / 512 = 86.13 Hz`) with **`172.3` writes/s** (`44100 / 256`), total qube wakeups were **`345.0/s` (`pipewire-pulse`) + `282.0/s` (`pipewire`) = `627/s`**, and dom0 `evtchn:pacat-simple-vc` fired **`86.1` IRQs/s** (`131.7` pacat wakeups/s).
   - Meanwhile, the qube wakeup numbers cited in `audio.md` (`330 vs 122 data-loop wakeups/s`, `node.latency 256/44100 vs 1166/44100`) were taken from `results/latq.txt`, where **`min-quantum` was NOT set** and the script merely changed the client's `--latency` request from `4096` to `16384`! And `results/minq2.txt` (`38` dom0 evtchn IRQs/s) did not measure the qube at all and ran at `load: 892%` saturation (`38/s` is slower than even a 46.9 Hz 1024-frame clock because of Xen CPU starvation).
3. **`force-quantum` / `lock-quantum` overrides:** `context.c:1238-1240` (`clock.force-quantum`) and `:1597-1603` (`s->force_quantum`, set by `PIPEWIRE_QUANTUM` or JACK clients) bypass `node_min_quantum` completely (clamped only by `default.clock.quantum-floor = 4`). Normal `node.latency` requests at 48 kHz *are* clamped to 1024.

#### c. WebRTC/Firefox history (#8415, PR #199) and latency budget
- **History:** Commit `c394ca2` (Jul 2022) set `default.clock.rate = 44100` and `min-quantum = max-quantum = 512` in `30_qubes.conf`. In `qubes-issues#8415`, Firefox/Signal calls suffered severe capture underruns and audio dropouts. `qubes-gui-agent-linux#199` (`77aa7b0`, Oct 2023) fixed `#8415` by removing `rate` and `max-quantum` and commenting out `#default.clock.min-quantum = 512` all at once (never testing `min-quantum = 1024` in isolation), followed by commit `92a144b` (DLL driver + `allowed-rates = [ 44100 48000 ]`). Because Patch 2 leaves `pipewire-pulse` negotiating `tlength = 3072 B` (< 1 quantum of 4096 B or 8192 B float32) when the graph quantum is clamped to 1024, WebRTC underflows in Firefox/Chromium are a genuine regression risk until `pipewire-pulse.conf.d/` is also configured and tested on real hardware.
- **Latency budget correction:** Playback-only arithmetic is sound (`8192 B / 176.4 B/ms = 46.4 ms` vchan target fill at `qubes-pw-module.c:1714,1731` + `21.3 ms` dom0 quantum + `3072 B / 176.4 B/ms = 17.4 ms` dom0 `tlength` ≈ `85–90+ ms`, with 256 -> 1024 @ 48 kHz adding `+16.0 ms` one-way). However, for **full-duplex WebRTC calls** (with mic attached), raising the qube graph quantum from 256 to 1024 adds **+16 ms on capture AND +16 ms on playback = +32 ms round-trip mouth-to-ear latency** (on top of capture's own 46.4 ms vchan target fill).

---

### 3. Special Check (3) & Finding 1: Per-cycle xrun warning rate-limit (`qubes-pw-module.c`)

- **Source & arithmetic check:** Confirmed `capture_stream_process()` (`qubes-pw-module.c:1197, 1236`) and `playback_stream_process()` (`:1303`) call `pw_log_warn()` unconditionally on every cycle in underrun/nobuf/overrun states. On real-hardware `disp4869`, `/var/log/journal` is persistent on `/dev/mapper/dmroot` (not `/run` tmpfs), so `47–190 entries/s * ~0.3–0.5 KB * 3600 s ≈ 51–342 MB/h` genuinely becomes CoW disk writes to the qube's volatile layer (2048-frame default capture streams run at `23.4/s ≈ 25–42 MB/h`).
- **Security signal check:** Does **not** hide recording attempts without a mic from dom0/AudioVM:
  - `qubes-pw-module.c:1078-1100` still sends `QUBES_PA_SOURCE_START_CMD` on the control vchan.
  - Dom0 `pacat-simple-vchan.c:461-472` still logs `"Recording requested but not allowed"` and writes `/audio-input-request/<vm> = "1"`, which `qubesguidaemon/mic.py:250-284` watches to emit `audio-input-blocked`.
  - Inside the qube (untrusted domain), the first warning still logs immediately.
  - **Minor intra-qube diagnostic gap:** Because Patch 1 never resets `stream->xrun_log` / `stream->nobuf_log` in `rt_set_stream_state(stream, false)` (`:1034`), if App A briefly probes the mic and closes it, and App B opens the mic `< 10 s` later and closes it before 10 s elapse, App B's attempt produces **0** lines in the qube's user journal (dom0 still sees both `START_CMD` transitions). Also, the first warning prints `(0 similar messages suppressed)`.
- **Pre-fail / post-pass test verification (`run-test-xrun-log.sh` & `test-xrun-log.c`):**
  Re-ran on AWS:
  ```
  == module (patched) compiles with the upstream Makefile flags (-Werror):
     OK
  == prefix
  cycles=1000 underrun_warnings=1000 nobuf_warnings=1000 overrun_warnings=1000
  FAIL (expected exactly 1 warning of each kind)
     exit=1
  == postfix
  cycles=1000 underrun_warnings=1 nobuf_warnings=1 overrun_warnings=1
  PASS
     exit=0
  ```
  The test genuinely compiles the real `qubes-pw-module.c` with `-Wall -Wextra -Werror -fsanitize=address,undefined` and fails pre-fix / passes post-fix. **Test gap:** All 1000 cycles run in `< 1 ms` using real `CLOCK_MONOTONIC` without mocking time across the 10-second boundary, so it never verifies that logging **resumes** after 10 s or that `suppressed` equals `999`.

---

### 4. Special Check (4): "Idle and corked costs nothing" claims vs the code

- **Qube side (idle & corked):** Verified in both source and real hardware:
  - In `qubes-pw-module.c:650` (`add_stream`) and `:1034-1038` (`rt_set_stream_state(stream, false)` on `PW_STREAM_STATE_PAUSED`/`UNCONNECTED`), both `timerfd`s are disarmed (`set_timeout(stream, 0)`), and the vchan event-channel FDs and QubesDB watch FD sit passively in `epoll_wait` with zero polling timers.
  - Even when an active stream transitions from playing to `pa_stream_cork(1)`, PipeWire `context.c:1461` (`qubes-sink` does not set `always_process`) immediately marks the driver non-runnable and transitions `qubes-pw-module` to `PW_STREAM_STATE_PAUSED` without waiting for WirePlumber's 5 s suspend timeout, immediately sending `QUBES_PA_SINK_CORK_CMD` (`:1058-1075`).
  - Real-hardware check on `disp4869` (`uptime = 710,815 s` = 8.23 days): `pipewire` used `2` clock ticks (`0.02 s` total CPU, `1 + 1` `evtchn:pipewire` interrupts total), `wireplumber` used `10` ticks (`0.10 s` total CPU), and `pipewire-pulse` was not running.
- **Nuances & corrections to the report's claims:**
  1. **"Paused media in browsers therefore costs nothing" overgeneralizes from `START_CORKED`:** `scripts/pacork.py corked` only tested opening a stream with `PA_STREAM_START_CORKED` that never played. In real browsers, while Firefox (`cubeb-pulse-rs`) corks shortly after pause, Chromium keeps silent audio output streams uncorked for several seconds before stopping, and active WebAudio `AudioContext`s or muted call tabs hold an **uncorked silent stream** (`state 2b`, costing ~250 dom0 + ~105 qube wakeups/s).
  2. **State 1 table vs raw log (`pb-audio-s1-idle.txt`):** The state table reports `0 (graph idle)` for dom0 `pipewire + pipewire-pulse` in State 1, whereas `results/pb-audio-s1-idle.txt:38-39` actually measured `3.55` and `2.55` wakeups/s in dom0 `pipewire` and `pipewire-pulse` (likely transient stream startup/suspend from concurrent lab VMs; `results/pb-audio-s2a-corked.txt:55-57` does confirm `0.00 / 0.00` over 60 s once settled).
  3. **Dom0 per-qube idle tick cost:** Each connected `pacat-simple-vchan`'s 5-second timer (`0.20` wakeups/s) currently executes 1 `EVTCHNOP_status` hypercall (`pacat-simple-vchan.c:899` -> `vchan/io.c:267`) plus 8 GLib eventfd `write()`s (`1.6 writes/s`), 1 eventfd `read()`, and 2 `poll()`s per tick (eliminated by Finding 3).

---

### 5. Finding 4 & Minor Items (5–10) Corrections

- **Finding 4 (`sys-net`, `sys-usb`, `sys-whonix`, `sys-firewall`):**
  1. **Fix Option 1 breaks `sys-audio`:** `qvm_start_daemon.py` checks features in **both** `start_audio()` (`:870`, initial scan) and `on_domain_start()` (`:927`, VM boot). More importantly, when `qvm-start-daemon` runs inside `sys-audio`, `/etc/qubes/policy.d/50-sys-audio.policy` (`qubes-mgmt-salt-dom0-virtual-machines/qvm/sys-audio.sls:58-59`) only allows `admin.vm.feature.CheckWithTemplate` for `+audio` and `+audio-model`. Calling `vm.features.check_with_template("service.minimal-netvm", False)` in `qvm_start_daemon.py` without extending `50-sys-audio.policy` raises `QubesDaemonAccessError` in `sys-audio`, **breaking audio daemon startup for every qube using `sys-audio`**.
  2. **Fix Option 2 (`audiovm: ''` / `audio: false`) leaves `pipewire` + `wireplumber` running in `sys-firewall`:** `40_minimal.conf` only skips `pipewire.service` when `/var/run/qubes-service/minimal-{netvm,usbvm}` exists. With `audiovm: ''`, `qubes-pw-module.c:664` (`domid < 0`) skips vchan ring creation and dom0 skips `pacat`, **but** `pipewire` and `wireplumber` (38 MB RSS / 8.4 MB anon) still run inside `sys-firewall` unless `pipewire.service` is also conditioned on audio availability.
  3. **Unconnected `pacat` wakeups:** The `0.55–0.65` wakeups/s in `s1-idle` (`pb-audio-s1-idle.txt:40-42`) came from the two `libxenstore` watch threads (`vchan/init.c:202`) waking on lab-wide xenstore churn; in calm intervals (`pb-audio-s2a-corked.txt:21-23`), unconnected `pacat` wakes at `0.20/s` like connected idle `pacat`.
- **Finding 9 (Legacy PulseAudio agent reconnect):** In `pacat-simple-vchan.c:1178, 1250, 1397`, `memset(&u, 0, sizeof(u))` precedes the `main:` label, so `u.play_corked` survives an in-process vchan-EOF `goto main;` reconnect and `:572` re-corks the stream. The stream stays uncorked only when `pacat-simple-vchan` is started as a **new process** while the legacy `pulseaudio-qubes` sink is already `PA_SINK_SUSPENDED`.
- **Observation (`pacat -l` `tlength = 4096 B`):** `4096 B` is greater than `3763 B` (1024 frames @ 48 kHz scaled to 44.1 kHz S16LE stereo), not smaller; `pipewire-pulse` reduces it to `3072 B` (`< 3763 B`) because `PA_STREAM_ADJUST_LATENCY` subtracts `minreq` (`1024 B`) in `pulse-server.c:489-490`.
