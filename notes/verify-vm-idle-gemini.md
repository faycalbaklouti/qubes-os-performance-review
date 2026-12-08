# Adversarial Verification Report: `vm-idle` (`gemini`)

Reviewer: `gemini` (`gemini-4-carbon`), 2026-12-08  
Target report: `/srv/qubes-lab/runs/perf-broad-20261208/notes/vm-idle.md`  
Patches reviewed: `/srv/qubes-lab/runs/perf-broad-20261208/patches/vm-idle-*.patch` (4 patches)  
Artifacts & C harnesses re-tested: `/srv/qubes-lab/runs/perf-broad-20261208/bench/vm-idle/`

---

## Summary Verdict Table

| # | Finding in `vm-idle.md` | Verdict | Key Adversarial Corrections / Blockers |
|---|---|---|---|
| 1 | `meminfo-writer` 100 ms fixed polling + adaptive backoff patches (`main-0002`, `release4.3`) | **DOWNGRADED** | Idle cost (49.97 µs/wakeup, 93% wakeup overhead) **confirmed**, and `sim` passes under ASan/UBSan. **Downgraded** because: (a) `headroom_us` (`1 GiB/s`) lets the *sampling sleep alone* consume 100% of free RAM before `meminfo-writer` even wakes, leaving **0 ms / 0 MiB** for the ~100–500 ms `qmemman` + donor-balloon round-trip (`systemstate.py:517-528`) while real page-fault bursts hit 2–5+ GiB/s (risking reclaim/swap/OOM in idle qubes with 0.5–1.2 GiB headroom); (b) `Cached` includes non-droppable `Shmem` (`tmpfs`), inflating `headroom_us` and masking memory fullness until swap occurs; (c) once `total_available_mem <= 0`, `systemstate.py:199`'s `-16 MiB` target offset forces `DomTotal < 1.3 * used` across **100% of qubes** (`used > 165 MiB`), giving **0% savings** (not "partial") on memory-tight hosts; (d) `sys-net`/`sys-usb` (`maxmem=0`) do not run `meminfo-writer` (11 writers, not 13, for 12 typical qubes + dom0); (e) patch header path is `a/meminfo-writer.c` instead of `a/qmemman/meminfo-writer.c`. |
| 2 | `main` / `v4.4.0`: `memory/swapinfo` rewritten on every 100 ms tick (`main-0001` patch) | **CONFIRMED-WITH-CORRECTIONS** | Bug, scope (`main`/`v4.4.0` only; `release4.3` `v4.3.19`/`v4.3.20` unaffected), live xenstored impact, and `-1` sentinel fix **confirmed** (initial `"0"` still sent; ASan/UBSan `1200 -> 1` and `801 -> 3`). **Corrections:** (a) patch diff header uses `a/meminfo-writer.c` instead of `a/qmemman/meminfo-writer.c` (`git apply` fails at repo root without `--directory=qmemman`); (b) `maxmem=0` PCI qubes (`sys-net`, `sys-usb`) do not run `meminfo-writer` (~110 writes/s for 12 typical qubes + dom0). |
| 3 | `qubes-update-check` redundant per-AppVM downloads + immediate fire at `qvm-unpause` | **CONFIRMED-WITH-CORRECTIONS** | Waste (259–489 MB peak, 0.85–4.4 s CPU, 0.26 s fire after `qvm-unpause`, plus 185 MB wasted in `netvm=None` qubes and ignored checks in `outdated_volumes` qubes) **confirmed**. **Security blocker in Option (a):** skipping checks because a template was *"checked in the last 24 h"* violates **Hard Security Invariants #1 & #2** if driven by AppVM `qubes.NotifyUpdates` `0` reports — `misc.py:163` deliberately ignores `0` from untrusted AppVMs so a compromised AppVM cannot spoof `0` and silence update notifications across all sibling AppVMs (and if set on boot, an offline `vault` booting first suppresses checks). Safe subset: dom0 flag only when template `updates-available` is **already `True`**, AppVM has `outdated_volumes`, or `netvm=None` without updates-proxy. |
| 4 | Debian `print-applet.desktop` starts in every GUI qube (`control-printer-icon.sh` dead branch) | **CONFIRMED-WITH-CORRECTIONS** | Dead branch and ~23.5 MB `qmemman` `pref_mem` cost (`18.1 MB anon * 1.3`) **confirmed**. **Corrections:** (a) reject the report's alternative of calling `control-printer-icon.sh` from `qubes-misc-post`: line 7 skips Standalone/TemplateVMs (`! is_fully_persistent`) and line 10's re-enable regex (`s/;QUBES//`) never matches line 13's `NotShowIn=QUBES;\1`; (b) prefer `AutostartCondition=if-exists /run/qubes-service/cups` in `autostart-dropins/print-applet.desktop` (supported by `qubes-session-autostart:55-61`); (c) note users with remote `~/.cups/client.conf` and local `cups` service off lose the job-status tray icon unless overridden in `~/.config/autostart/`. |
| 5 | `qrexec-agent` 1 s wakeup removal (`vm-idle-qubes-core-qrexec-agent-idle-timeout.patch`) | **CONFIRMED-WITH-CORRECTIONS** | 1 wakeup/s cost, trigger timeout logic, and race-free vchan/signal main-loop waiting **confirmed** (ASan/UBSan idle test: `6 -> 0` ctx switches in 6 s; 9/9 trigger tests pass). **Patch bug found & live-reproduced:** blocking `SIGTERM` in `qrexec-agent`'s process mask leaks **`SigBlk` with `SIGTERM` blocked** across `fork()` + `execvp()` into `/usr/bin/logger` (`open_logger.c:25-31`, called before `do_exec()` at `qrexec-agent-data.c:176,308`) — `/usr/bin/logger` **ignores `SIGTERM` (`SigBlk: 0000000000014000`, `survived SIGTERM = True`)** — and blocks `SIGTERM` in the `handle_new_process()` data child during 120 s vchan connect/handshake. Also patch path is `a/qrexec-agent.c` instead of `a/agent/qrexec-agent.c`, and `terminate_requested` lacks `volatile sig_atomic_t`. |
| 6 | `Persistent=true` distro timers re-run at every AppVM boot | **DOWNGRADED** | Mechanism (`#10599`) confirmed, and gating `raid-check`, `e2scrub_all`, `dpkg-db-backup` on `/run/qubes/persistent-full` is safe. **Downgraded** for two errors: (a) ranked table claims *"seconds of CPU/IO per boot"*, whereas real-hardware `systemctl status` on `disp4869` shows the Fedora boot timers (`unbound-anchor` + `raid-check`) take **17 ms + 12 ms = 29 ms CPU total** (since `logrotate`/`fstrim` are kept and run 13–42 min later); (b) **false security claim** that *"Templates keep refreshing the DNSSEC anchor"* — Qubes TemplateVMs have `netvm=None` (only `127.0.0.1:8082` HTTP updates proxy, no DNS/53 or direct HTTPS), so `unbound-anchor` **cannot** refresh `root.key` in templates; disabling it in AppVMs/ProxyVMs breaks RFC 5011 root KSK rollover for any online qube using `unbound`. |
| 7 | GUI agent 1 s `poll()` wakeup (`gui-agent/txrx-vchan.c:88`) | **CONFIRMED** | Verified in `txrx-vchan.c:88,94,110-115` and `vmside.c:3138,3164-3175`: `wait_for_vchan_or_argfd()` loops while `ret == 0`, so the 1 s timeout exists solely for `libvchan_is_open()` (`vchan/io.c:264-275` `xc_evtchn_status` check after an unclean `qubes-guid` crash or GUIVM destroy). Trade-off and scope stated accurately. |
| 8 | `icon-sender` memory (16.5 MB fresh, 30.6 MB after 8.1 days) | **CONFIRMED-WITH-CORRECTIONS** | Footprint and "unverified growth cause" tier are honest; confirmed on RH that `xcffib.Cookie` has no `__del__`, so `ChangeWindowAttributesChecked` (`:78`) without `.check()`/`.discard_reply()` leaks `libxcb` `BadWindow` error structs in `c->in.replies`, and `window_queue` (`:68,:314-320`) lacks `DestroyNotifyEvent` cleanup. **Correction:** switching to *unchecked* `ChangeWindowAttributes` raises `xcffib.xproto.WindowError` inside `for ev in iter(self.conn.poll_for_event, None):` (`:313`), crashing `send_icons()` (`:365-378`) and permanently killing `icon-sender` after 5 transient windows (`restart_tries = 5`); use `.discard_reply()` or catch `WindowError` inside the poll loop. |
| 9 | Fedora `abrt` (4 daemons, ~8.5 MB anon, ~0 wakeups) | **CONFIRMED-WITH-CORRECTIONS** | Memory (~8.5–8.7 MB anon, ~0 wakeups) and `abrtd.service.d/30_qubes.conf` confirmed. **Factual correction:** report claims *"the xfce template has no abrt GUI"* — **false** on `disp4869` (`fedora-44-xfce`): `abrt-desktop-2.17.9`, `abrt-gui-2.17.9`, `gnome-abrt-1.4.3`, and `/etc/xdg/autostart/org.freedesktop.problems.applet.desktop` (`abrt-applet --gapplication-service`) **are** installed by default (`@xfce-desktop`), providing in-session crash notifications and GUI backtrace inspection in AppVMs. Disabling `abrt` in AppVMs removes user-visible functionality where apps actually run. |
| 10 | Debian small items (`haveged`, `wpa_supplicant.service`, `xiccd`) | **CONFIRMED-WITH-CORRECTIONS** | Verified `fi.w1.wpa_supplicant1.service` has `SystemdService=wpa_supplicant.service`, so `disable wpa_supplicant.service` in `75-qubes-vm.preset` (matching Fedora) keeps D-Bus activation working for NetworkManager in `sys-net`. `haveged` (~0.5 wakeups/s, 3.2 MB anon) and `qubes-random-seed.sh` verified (note `qubes-random-seed.sh` writes to `/dev/urandom` without `RNDADDTOENTCNT`, relying on Linux 5.18+ CRNG CPU/jitter init; coordinate with `#673`/`#4169`). |

---

## Detailed Adversarial Verification & Evidence

### 1. `meminfo-writer` 100 ms Polling & Adaptive Backoff (`DOWNGRADED`)

- **Code & upstream check:** Verified `qubes-linux-utils` `main` (`caf6beb0f4a5`) `qmemman/meminfo-writer.c:78-109, 148-174, 244-261` and `release4.3` (`v4.3.19` and `v4.3.20` `252cbdb3450b`, whose `qmemman/meminfo-writer.c` is byte-identical to `v4.3.19`). Not changed or fixed upstream.
- **Arithmetic & C harness re-run (AWS, ASan + UBSan):**
  - Re-checked RH `/proc/541/schedstat`: `364,411,173,677 ns / 7,292,662 slices = 49.97 µs/wakeup`; over `195.4 h` (`703,440 s`) = `10.37 wakeups/s` and `0.0518%` CPU. Warm-cache loop (`3.53–3.83 µs`) is `7.1–7.7%` of `49.97 µs`, confirming ~93% wakeup/cache-cold overhead.
  - Re-compiled and ran `bench/vm-idle/bench.c` and `bench/vm-idle/sim/run_tests.sh` on AWS with `gcc -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined -fno-sanitize=alignment`:
    ```text
    pread(/proc/meminfo, 1671 bytes):     3.53 us
    upstream parse() incl. malloc:        3.31 us
    full update() minus xenstore:         7.18 us
    TOTAL failed assertions across variants: 9
    ```
    All 9 failed assertions are in the unpatched/swapfix-only baselines (`r43-v4.3.19`: 2 idle poll-rate failures; `upstream-main`: 2 idle poll-rate + 3 swapinfo-storm failures; `swapfix`: 2 idle poll-rate failures); `r43-adaptive` and `swapfix-adaptive` have **0 failures**.
  - Checked `SIGUSR1`/pidfile (`argc == 4` in qubes) and `argc == 3` (in dom0), xenstore keys/values/thresholds, negative `headroom_us` clamping when `sample_used_mem > sample_mem_total`, and 64-bit overflow in `(sample_mem_total - sample_used_mem) * 1000000 / BURST_KB_PER_S` (safe up to exabytes).
- **Interplay with `qmemman` (`qubes-core-admin/qubes/qmemman/*`) — 4 flaws requiring downgrade:**
  1. **`headroom_us` (`BURST_KB_PER_S = 1 GiB/s`) leaves zero margin for `qmemman` + ballooning latency:**
     `next_delay()` caps `cur_delay` at `(sample_mem_total - sample_used_mem) / (1 GiB/s)`. If a 1 GiB/s burst begins right after a stable sample (or after a `< 3.75 MB` quiet tick), **100% of the qube's headroom is exhausted before `meminfo-writer` even wakes up to read `/proc/meminfo`**. After `meminfo-writer` writes `memory/meminfo`, `qmemmand` still has to wake, acquire `GLOBAL_LOCK`, and run `SystemState.do_balance()` (`qubes/qmemman/systemstate.py:491-550`). Because `balance_when_enough_mem()` distributes all spare host RAM across running domains leaving only `XEN_FREE_MEM_LEFT = 50 MiB` free in Xen (`systemstate.py:34,500-502`), `do_balance()` almost always hits `self.get_free_xen_mem() - (mem - dom.mem_actual) < 0.9 * XEN_FREE_MEM_LEFT` (`:518-521`) and **sleeps `BALLOON_DELAY = 100 ms` (up to 5× = 500 ms, `:517-528`)** waiting for donor qubes' `xen-balloon` threads to surrender pages before calling `self.mem_set(domid, mem)` (`:549`) for the growing qube!
     Furthermore, modern user-space page-fault bursts (`calloc`/`memset`, browser/WASM heaps, Python/Rust allocations, `zstd -d`, linker runs) easily allocate at **2–5 GiB/s**. In an idle qube with `1.2 GiB` headroom (`cur_delay = 1000 ms`), a `1.4 GiB` burst at `2 GiB/s` hits `current_kb` at ~600 ms while `meminfo-writer` is still asleep for another 400 ms (today: detected at `<= 100 ms` with ~1 GiB headroom still left to absorb donor ballooning), causing avoidable direct reclaim, virtual-disk swap thrashing, or `ENOMEM`/`systemd-oomd` kills if swap is full or disabled.
     *Mitigation if pursued:* `max_delay` should be capped much lower (e.g., `250–300 ms`, still cutting 60–70% of wakeups) and `headroom_us` must subtract a fixed `qmemman` pipeline reserve (e.g. `250 ms * BURST_KB_PER_S`) using a realistic `2–3 GiB/s` burst rate.
  2. **`Cached` includes `Shmem` (`tmpfs`), creating false headroom:**
     In `meminfo-writer.c:79`, `used_mem = MemTotal - Buffers - Cached - MemFree + SwapTotal - SwapFree`. Linux `/proc/meminfo` `Cached` includes `Shmem` (`/tmp`, `/dev/shm`, `/run`, `memfd`), which **cannot be reclaimed without swapping**. If a qube holds 500 MiB in `/tmp` (`disp4869` has 1.0 GiB `/tmp` tmpfs), 300 MiB anon, and 50 MiB `MemFree` (`DomTotal = 850 MiB`), `meminfo-writer` sees `used_mem = 300 MiB` (`35% < 76.9%`) and `550 MiB` headroom (`cur_delay ≈ 537 ms`) when real non-swap available RAM is only **50 MiB**, delaying reaction once `/tmp` + anon spills into swap by ~440 ms compared to 100 ms polling.
     *(Note on swap-counted-as-used:* When `SwapUsed > 0` already, `sample_mem_total - sample_used_mem = (Buffers + Cached + MemFree) - SwapUsed` underestimates real free+cache RAM by `SwapUsed` — verified on live `disp4869` where `MemTotal=8,102,336 kB`, `DomTotal=8,175,228 kB`, `SwapUsed=668,168 kB`, `used_mem=5,833,420 kB` (`71.35%`) — which errs on the *conservative* / shorter-delay side, not the unsafe side.)
  3. **Zero wakeup reduction (not "partial") once host RAM is tight (`total_available_mem <= 0`):**
     When `sum(pref_mem) >= host RAM`, `balance_when_low_on_mem()` (`algo.py:179-214`) balloons every donor down to `pref_mem = 1.3 * used` (within a `10 MiB` deadband at `:198`), while acceptors sit at `<= pref_mem`. Crucially, `SystemState.mem_set()` (`systemstate.py:196-200`) writes `memory/target = val / 1024 - 16 * 1024` (**16 MiB less** than `val`). Thus even a donor sitting at the top of the `10 MiB` deadband (`val = 1.3 * used + 10 MiB`) has guest `DomTotal = current_kb ≈ 1.3 * used - 6 MiB < 1.3 * used`, making `sample_used_mem / 10 > (sample_mem_total + 12) / 13` **strictly true for 100% of qubes** (for any `used > 165 MiB`). Savings on memory-constrained laptops are therefore **0%**, and occur only while `total_available_mem > 0`.
  4. **Desktop writer count & patch format:**
     - `notes/lab-idle-baseline-20261208-0010.txt` confirms `sys-net` and `sys-usb` (`maxmem=0` due to PCI passthrough) do **not** run `meminfo-writer`; 12 typical qubes + dom0 run **11** writers (~95–100 wakeups/s saved when spare RAM exists), not 13.
     - Both `vm-idle-qubes-linux-utils-main-0002-meminfo-writer-backoff.patch` and `vm-idle-qubes-linux-utils-release4.3-meminfo-writer-backoff.patch` have diff header `a/meminfo-writer.c` instead of `a/qmemman/meminfo-writer.c`:
       `git apply --check .../vm-idle-qubes-linux-utils-main-0001-swapinfo-every-tick.patch` -> `error: meminfo-writer.c: No such file or directory` (applies cleanly only with `--directory=qmemman`).
- **Security & timing-channel check:** Passes. Confined to guest (and dom0's own writer), identical xenstore protocol and `algo.py:37-44` sanitization. Cross-qube `qmemman` timing resolution is never finer than the existing 100 ms tick (strictly coarser for spontaneous bursts; compromised qubes can already write `memory/meminfo` directly at arbitrary rates).

---

### 2. `main` / `v4.4.0`: `memory/swapinfo` Rewritten Every 100 ms Tick (`CONFIRMED-WITH-CORRECTIONS`)

- **Code & scope verified:** `qubes-linux-utils` `main` (`caf6beb0f4a5`) and tag `v4.4.0` (`47486df423c0`) `qmemman/meminfo-writer.c:15,96-105,128-131`. `prev_used_swap` starts at `0`, and line 100 checks `if (used_swap_diff > used_swap_change_threshold || prev_used_swap == 0)`. Whenever `used_swap == 0`, `prev_used_swap` remains `0` and `"0"` is written to `memory/swapinfo` 10 times/s forever (including after swap returns from `> 0` back to `0`). `release4.3` (`v4.3.19`, `v4.3.20` `252cbdb3450b`) has no `swapinfo` code and is unaffected.
- **Sentinel correctness & tests:** `long prev_used_swap = -1;` + `|| prev_used_swap < 0` (`vm-idle-qubes-linux-utils-main-0001-swapinfo-every-tick.patch`) sends the initial `"0"` (or initial `> 0`) report on the first sample, suppresses redundant `"0"` writes, reports `0 -> 50 MB -> 0` in 3 writes instead of 801, and cannot re-enter `< 0` because `prev_used_swap` is only assigned inside `if (used_swap >= 0)`. Verified under ASan/UBSan in `sim/run_tests.sh`.
- **Corrections:**
  1. Fix patch header path from `a/meminfo-writer.c` to `a/qmemman/meminfo-writer.c`.
  2. In the ranked table ("every qube and dom0", `~130/s`), qualify "every qube **with memory balancing** and dom0" (`qubesvm.py:3150` skips `maxmem=0` PCI qubes like `sys-net`/`sys-usb`, so ~110/s for 12 typical qubes + dom0).

---

### 3. `qubes-update-check`: Redundant Downloads & Immediate Unpause Execution (`CONFIRMED-WITH-CORRECTIONS`)

- **Code & evidence verified:** `qubes-core-agent-linux` `vm-systemd/qubes-update-check.timer:6-7`, `package-managers/upgrades-installed-check:33,42,44`, `package-managers/upgrades-status-notify:5-28`, `vm-systemd/qubes-sysinit.sh:9-12`; `qubes-core-admin` `qubes/api/misc.py:127-170`, `qubes/vm/dispvm.py:730`. RH journal metrics (0.85–4.4 s CPU, 259–489 MB peak RAM) and lab pause/unpause trace (service started 0.26 s after `qvm-unpause`, 185.1 MB peak RAM even with `no netvm`) are exact.
- **Additional waste visible in `misc.py:167` and `pb-idle-3`:** `misc.py:167` (`if self.src.storage.outdated_volumes: return`) unconditionally discards reports from outdated AppVMs, and offline AppVMs (`netvm=None` without updates-proxy, e.g. `vault`) still run `dnf check-update` / `apt-get update` and burn ~185 MB failing DNS.
- **Security violation in Option (a)'s *"or checked in the last 24 h"* clause:**
  - `qubes/api/misc.py:154-164` intentionally trusts `update_count == 0` **only** from `self.src.updateable` (the TemplateVM/StandaloneVM itself) and **ignores `0` from AppVMs** (`# Ignore no-updates info`).
  - If dom0 suppressed AppVM update checks for 24 h based on an AppVM reporting `0` ("checked, no updates"), **a compromised untrusted AppVM (`untrusted` / disposable) could send `qubes.NotifyUpdates` = `0` once a day and suppress template update checks across all sibling AppVMs (`work`, `sys-net`, `sys-firewall`) forever**, violating **Hard Security Invariants #1 and #2**. Conversely, if dom0 marked "checked" merely when the first AppVM started, an offline AppVM (`vault`) starting first would suppress checks in online AppVMs.
  - **Safe fix:** Restrict Option (a)'s dom0→qube skip hint strictly to states dom0 already knows authoritatively: (1) template `updates-available` is **already `True`**, (2) AppVM has `outdated_volumes`, or (3) AppVM has `netvm=None` (and does not provide network / updates-proxy). Combine with Option (c) (reset/delay timer across preloaded-disposable unpause) and Option (b) (`RandomizedDelaySec`).

---

### 4. Debian `print-applet.desktop` Autostart (`CONFIRMED-WITH-CORRECTIONS`)

- **Code & arithmetic verified:** `init/control-printer-icon.sh:7-15` is only invoked by `vm-systemd/cups.service.d/30_qubes.conf:6` (gated on `ConditionPathExists=/var/run/qubes-service/cups`) and legacy SysV `vm-init.d/qubes-core:26`. Under systemd with `cups` disabled, line 13 is dead code. Saving `18,084 kB` anon reduces `meminfo-writer` `used_mem` by `18.1 MB` (`Cached` shared libs are subtracted by `meminfo-writer.c:79`), reducing `qmemman` `pref_mem` (`1.3×`) by ~`23.5 MB`.
- **Corrections:**
  1. **Do NOT use the report's alternative (`control-printer-icon.sh` from `qubes-misc-post`):** `control-printer-icon.sh` has two bugs: line 7 (`if ! is_fully_persistent`) fails to hide the applet in StandaloneVMs/TemplateVMs when `cups` is off, and line 10's re-enable `sed` (`s/;QUBES//`) fails to match line 13's `NotShowIn=QUBES;\1` (missing leading `;`), leaving the icon permanently hidden if `cups` is later enabled!
  2. **Cleaner drop-in:** Use `AutostartCondition=if-exists /run/qubes-service/cups` in `autostart-dropins/print-applet.desktop` (supported directly by `app-menu/qubes-session-autostart:55-61` and already used by `autostart-dropins/org.gnome.Evolution-alarm-notify.desktop`), avoiding an extra shell exec and avoiding hardcoding `system-config-printer-applet`.
  3. **User functionality note:** Direct printing from GTK/Qt/Firefox/LibreOffice to network/IPP printers or remote CUPS servers (`~/.cups/client.conf`) works without `system-config-printer-applet`, which only shows a tray job-queue / D-Bus `NewPrinterNotification` icon; users wanting the tray applet for a remote `client.conf` without local `cups` service can copy `print-applet.desktop` to `~/.config/autostart/` (`qubes-session-autostart:93` gives `$HOME` priority over drop-ins).

---

### 5. `qrexec-agent` 1 s Wakeup Removal (`CONFIRMED-WITH-CORRECTIONS`)

- **Code & wakeup/hang audit:** Verified `qubes-core-qrexec` `agent/qrexec-agent.c:845-862, 1052-1142` (`main` `af105736920a` and `release4.3` `v4.3.15` `205db68abd6d`), `libqrexec/txrx-vchan.c:32-50`, and Xen `tools/libs/vchan/io.c:148-155, 190-197`.
  - `expire_trigger_clients()` (`5 s` `TRIGGER_CLIENT_TIMEOUT`) is indeed the sole timer-driven action in the main loop (`ctrl_vchan` disconnect liveness was not checked on timeout upstream either).
  - `trigger_clients_timeout()` properly computes monotonic time remaining, clamps already-due deadlines to `{0, 0}` (avoiding negative `timespec` `EINVAL` or missed expiry), and runs even when `ctrl_vchan` buffer space is full (`nfds == 1`).
  - `libxenvchan_data_ready()` and `libxenvchan_buffer_space()` post `VCHAN_NOTIFY_WRITE` / `VCHAN_NOTIFY_READ` with `xen_mb()` *before* reading ring indices, and `ppoll_vchan()` re-checks `libvchan_data_ready(ctrl) > 0` before `ppoll()`, so there is no lost-wakeup race on vchan rings.
  - Re-compiled with `clang -Wall -Wextra -Werror -fsanitize=address,undefined` (`BACKEND_VMM=socket`): `test_idle_wakeups.py` fails pre-fix (`6` ctx switches in 6 s) and passes post-fix (`0` in 6 s); all 9 trigger tests pass.
- **Regression bug in `vm-idle-qubes-core-qrexec-agent-idle-timeout.patch` (live-reproduced):**
  1. **Blocked `SIGTERM` (`SigBlk`) leaked to `/usr/bin/logger` and `handle_new_process` child:**
     The report states *"Children reset their signal mask before exec (`:169-170`, `:570-571`)."* However, `:169-170` is inside `do_exec()`. For every non-fork-server service call (`MSG_JUST_EXEC`, `nogui:`, root calls, calls before fork-server starts, `skip-service-descriptor=true`), `qrexec-agent` forks in `handle_new_process()` (`agent/qrexec-agent-data.c:331`), which calls `open_logger()` (`libqrexec/open_logger.c:25-31`, from `qrexec-agent-data.c:176` and `:308`) **without resetting `sigprocmask`**. Because blocked signal masks persist across both `fork()` and `execvp()`, `/usr/bin/logger` now runs permanently with **`SIGTERM` blocked**! Furthermore, the `qrexec-agent` data-handling child itself has `SIGTERM` blocked throughout `qubes_wait_for_vchan_connection_with_timeout()` (up to 120 s `poll()`) and `handle_handshake()`.
     Live reproduction output on AWS (`clang -fsanitize=address,undefined`, `MSG_JUST_EXEC` `QUBESRPC` service):
     ```text
     === orig ===
     logger pid=4174554 SigBlk: 0000000000010000 -> SIGTERM_blocked=False
     logger survived SIGTERM? False

     === patched ===
     logger pid=4174707 SigBlk: 0000000000014000 -> SIGTERM_blocked=True
     logger survived SIGTERM? True
     ```
     *Required fix:* Clear `sigprocmask(SIG_SETMASK, &empty, NULL)` and reset `signal(SIGTERM, SIG_DFL)` immediately in the child of `handle_new_process()` (`agent/qrexec-agent-data.c:341`) and in `open_logger()` (`libqrexec/open_logger.c:30`). Also declare `static volatile sig_atomic_t terminate_requested;` at `agent/qrexec-agent.c:88` (currently plain `static int`, UB under C11 7.14.1.1p5).
  2. **Patch path header:** Fix `a/qrexec-agent.c` -> `a/agent/qrexec-agent.c` (`git apply` at repo root fails without `--directory=agent`).

---

### 6. Distro `Persistent=true` Timers at Every AppVM Boot (`DOWNGRADED`)

- **Verified:** `/run/qubes/persistent-full` exists (`vm-systemd/qubes-sysinit.sh:60`, `vm-systemd/qubes-relabel-root.service:8`), upstream `#10599` covers the shared mechanism, and gating `raid-check.service`, `e2scrub_all.service`, and `dpkg-db-backup.service` on `/run/qubes/persistent-full` is safe.
- **Why downgraded:**
  1. **Inflated summary impact (*"seconds of CPU/IO per boot"*):** On real hardware (`disp4869`, `systemctl status unbound-anchor.service raid-check.service`), the two Fedora units that actually ran at boot consumed **`17 ms` and `12 ms` CPU (`29 ms` total)** and `4.4M` / `1.5M` peak RAM:
     ```text
     unbound-anchor.service: Mem peak: 4.4M, CPU: 17ms
     raid-check.service:     Mem peak: 1.5M, CPU: 12ms
     ```
     The heavier timers (`logrotate`, `fstrim`) ran 31–41 min after boot and are *kept* by the proposal; only Debian's delayed `man-db.service` (+1h42m in `pb-idle-2`, not at boot) takes ~1 s.
  2. **False DNSSEC security argument on `unbound-anchor.service`:** The report claims *"Templates keep refreshing the DNSSEC anchor, which AppVMs inherit as they already do after every reboot."* In Qubes OS, default TemplateVMs have **`netvm=None`** (only `127.0.0.1:8082` `qubes-updates-proxy-forwarder` for package managers, with no DNS port 53 or direct HTTPS to `data.iana.org`), so `unbound-anchor.service` **always fails to reach the network in a TemplateVM**! Gating `unbound-anchor.service` on `/run/qubes/persistent-full` disables RFC 5011 root KSK rollover in online AppVMs/ProxyVMs/NetVMs running `unbound`, saving only 17 ms of CPU. Remove `unbound-anchor.service` from the proposed drop-ins.

---

### 7. GUI Agent 1 s Wakeup (`CONFIRMED`)

- Verified `qubes-gui-agent-linux` `gui-agent/txrx-vchan.c:88,94,110-115` and `gui-agent/vmside.c:3138,3164-3175`, plus `qubes-core-vchan-xen` `vchan/io.c:264-275`. `wait_for_vchan_or_argfd()` loops internally on `ret == 0` after calling `libvchan_is_open(vchan)`, so no X11/damage/clipboard event processing depends on the 1 s timeout — only detection of an unclean `qubes-guid` crash (where kernel close of `/dev/xen/evtchn` unbinds the interdomain port without signalling an event) or remote GUIVM destruction. Impact (`1 wakeup/s per GUI qube`) and reconnect-latency trade-off are accurate.

---

### 8. `icon-sender` Memory Footprint (`CONFIRMED-WITH-CORRECTIONS`)

- Verified `qubes-gui-agent-linux` `window-icon-updater/icon-sender:68,77-80,243,280-324,327-379` and RH `smaps_rollup` (`30,624 kB` anon+swap after 196 h vs `16,480 kB` fresh). Growth cause is honestly labeled **unverified**.
- Confirmed on `disp4869` (`inspect.getsource(xcffib.Cookie)`) that `xcffib.Cookie` has **no `__del__`**, so `ChangeWindowAttributesChecked` (`:78`) without `.check()` or `.discard_reply()` leaves `BadWindow` error packets allocated in `libxcb`'s `c->in.replies` queue whenever short-lived unmapped windows vanish before the request executes, and `self.window_queue` (`:68`) never removes XIDs on `DestroyNotifyEvent`.
- **Correction on proposed fix:** Do **not** blindly replace `ChangeWindowAttributesChecked` with unchecked `ChangeWindowAttributes`: in `xcffib`, an unchecked `BadWindow` lands in the X event stream and causes `self.conn.poll_for_event()` (`:313`) to raise `xcffib.xproto.WindowError`, aborting `send_icons()` (`:365-378` only catches `IOError`) and causing `IconSender.run()` (`:330-339`) to permanently exit after 5 transient windows within 5 s! Either call `.discard_reply()` on the checked cookie or catch `xcffib.xproto.WindowError` around `poll_for_event()` / `GetProperty().reply()`.

---

### 9. Fedora `abrt` in Every Qube (`CONFIRMED-WITH-CORRECTIONS`)

- Verified `qubes-core-agent-linux` `vm-systemd/abrtd.service.d/30_qubes.conf` (`minimal-netvm`/`minimal-usbvm` only), `qubes-builder-rpm` `template_rpm/packages_fedora_xfce.list` (`@xfce-desktop`), and ~8.5–8.7 MB anon across the 4 `abrt*` daemons (~0 wakeups).
- **Factual correction:** The report claims *"and the xfce template has no abrt GUI."* Inspection of `disp4869` (`fedora-44-xfce`, `xfce4-session-4.20.3-2.fc44`) refutes this:
  ```text
  $ rpm -qa 'abrt*' '*abrt*'
  gnome-abrt-1.4.3-9.fc44.x86_64
  abrt-gui-2.17.9-1.fc44.x86_64
  abrt-desktop-2.17.9-1.fc44.x86_64
  ...
  ```
  and `/etc/xdg/autostart/org.freedesktop.problems.applet.desktop` runs `abrt-applet --gapplication-service` (D-Bus service that notifies the user when an app crashes during the session and launches `gnome-abrt` "Problem Reporting"). Because users run applications in AppVMs/disposables rather than in TemplateVMs, gating `abrt` on `/run/qubes/persistent-full` disables in-session crash notifications and `gnome-abrt`/`abrt-cli` inspection where crashes actually happen. Keep labeled strictly as an optional UX/RAM trade-off.

---

### 10. Debian Small Items: `haveged`, `wpa_supplicant`, `xiccd` (`CONFIRMED-WITH-CORRECTIONS`)

- **`wpa_supplicant.service` (verified):** `/usr/share/dbus-1/system-services/fi.w1.wpa_supplicant1.service` contains `SystemdService=wpa_supplicant.service`. Adding `disable wpa_supplicant.service` to `vm-systemd/75-qubes-vm.preset` (alongside existing line 59 `disable wpa_supplicant@.service`, matching Fedora's preset) preserves on-demand D-Bus startup by NetworkManager in `sys-net` while saving ~3 MB PSS in non-Wi-Fi Debian qubes.
- **`haveged`:** Verified `vm-systemd/75-qubes-vm.preset:110`, `debian/control:68`, `qubes/vm/qubesvm.py:3184`, and `vm-systemd/qubes-random-seed.sh:2`. Note `qubes-random-seed.sh` redirects 64 base64-encoded dom0 random bytes into `/dev/urandom` without the `RNDADDTOENTCNT` ioctl (so it mixes dom0 entropy into the pool without crediting entropy count, while Linux 5.18+/6.x initializes CRNG via hardware `RDRAND` or built-in `try_to_generate_entropy()` timer jitter and never blocks `/dev/random` post-init). Coordinating with `#673` / `#4169` as stated is appropriate.
- **`xiccd`:** `colord.service` is already preset-disabled (`75-qubes-vm.preset:58`), and `pb-idle-2` confirms `colord` is not running (~1.6 MB PSS saved if disabled, negligible).
