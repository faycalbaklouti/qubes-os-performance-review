# Adversarial Verification Report — Area `netvm` (`gemini`)

Verifier: `gemini` adversarial verifier subagent, 2026-12-08  
Report under review: `/srv/qubes-lab/runs/perf-broad-20261208/notes/netvm.md`  
Supporting raw files checked: `notes/BRIEF.md`, `notes/lab-idle-baseline-20261208-0010.txt`, `notes/netvm-fwdbench-20261208.txt`, `notes/netvm-whonix-a2-20261208.txt`, `tmp-netvm/{fwdbench.sh,nvp-cpu.py,tcpx.py,m.py,spawn.py}`, `/srv/qubes-lab/scripts/update-live-qubes-via-sysnet.sh`, `src/qubes-core-agent-linux` @ `573c5c057134`, `src/qubes-mgmt-salt-dom0-virtual-machines` @ `e0836d5424d9`, and `src/whonix/*` (`sdwdate` @ `8bc75a5`, `helper-scripts` @ `12ff216`, `privleap` @ `f78dcfd`, `sdwdate-gui` @ `3b69460`, `tor-control-panel` @ `1c65cc0`, `security-misc` @ `3e4f1da`, `anon-gw-anonymizer-config` @ `d498a4a`, `whonix-firewall` @ `919cbd6`, `qubes-whonix` @ `f4176a7`, `usability-misc`).

---

## Verdict Summary Table

| Item in `netvm.md` | Verdict | Summary of Required Corrections / Reason |
|---|---|---|
| **Finding 1**: `sys-whonix` `sdwdate` preparation retry loop while Tor cannot connect | **CONFIRMED-WITH-CORRECTIONS** | Code paths, line numbers, live stuck-Tor state (`BOOTSTRAP PROGRESS=10`, `TLS_ERROR`, `circuit-established=0`), and partial upstream fixes in Kicksecure `trixie` (`helper-scripts` 3:55.4+, `tor-control-panel` 1:8.8) are verified. **Corrections:** (1) **Proposed Fix 1.5 #3 (exponential backoff up to 60 s) has an unacknowledged security & UX trade-off**: `sdwdate.py` sleeps synchronously (`time.sleep`), so Tor bootstrapping during a 60 s sleep does **not** wake `sdwdate` early; in default `whonix-firewall` (`firewall_mode=full`), workstations can transmit over newly built Tor circuits for up to ~56 s with an unsynchronized/skewed clock (fingerprinting/time-sync exposure), while after laptop resume (`suspend-pre` sets `timesync-fail-closed`), workstation network access is blocked for up to ~50 extra seconds after Tor is already ready, and `anondate-set` clock-skew self-repair is similarly delayed. Event-driven Tor ControlPort `STATUS_CLIENT` monitoring avoids both polling waste and sync delay. (2) Two sub-bugs (`sdwdate-gui` `IN_MODIFY` on `/run/tor` and `security-misc` non-`quiet` `pam_succeed_if.so`) do **not** drop to strictly "nothing once Tor is connected" — they still fire on every normal Tor `[notice]`/`[warn]` write (e.g., `onion-grater` connections from workstations) and every PAM session, though at ~100x lower rate. (3) `tor-control-panel` master (`1:8.9-1`, `1c65cc0`) deleted `tor_status.py` while `sdwdate-gui` master (`1:15.8-1`) still imports it at `sdwdate_gui_client.py:153` (`ImportError` hazard when 1:8.9 ships). |
| **Finding 2**: `journald` "~40 KiB written per log line" write amplification | **CONFIRMED-WITH-CORRECTIONS** | Real storage write amplification on `/dev/xvda3` (`ext4` persistent journal via `Storage=auto` + `/var/log/journal`), **not** a lab `forward_to_console` artifact (`forward_to_console` only shows up in `wchar` ~1.1 KiB/s and `khvcd`/dom0 `xenconsoled`, not `write_bytes` or `xvda3`). **Corrections:** (1) **Mechanism & scaling are NOT linear ("proportional to the log rate", fixed "~40 KiB per log line")**: Linux `account_page_dirtied()` charges `write_bytes` 4 KiB only on **clean -> dirty** page transitions once per ~30 s writeback cycle (`dirty_expire_centisecs=3000`). A live 1 Hz sample in `sys-whonix` proved ~95 entries right after writeback dirtied **13,284 KiB** (~140 KiB/entry across `system.journal` + `user-1000.journal` 233 KiB data hash tables and scattered `DataObject`/`EntryArrayObject` pages), after which **~25 entries at `t=10s` (`d_wchar=2340 B`) dirtied `0.0 KiB`**. (2) Because scaling is sublinear/working-set-bounded, reducing log rate from 13.7 to 8.5 lines/s in 1.4 will likely save **less** than the linear 42 KiB/entry model predicts, and conversely `netvm.md` overestimated quiet `sys-firewall` by **12x** ("estimated ~6 KiB/s ... not measured" — whereas `lab-idle-baseline-20261208-0010.txt` **did** measure `sys-firewall` `xvda3` at **`0.5 KiB/s`**). |
| **Finding 3**: `sys-net` (and VPN qubes) flowtable fast-path (`qubes-nmhook` `group 1` proposal) | **DOWNGRADED** | Code observation (`group 1` only set on `vif` uplinks by `setup-ip:42,99`) and microbenchmark arithmetic (`0.73 CPU-s/GiB` ≈ `0.93 µs/pkt` on non-nested Granite Rapids `veth`, of which `0.60 CPU-s/GiB` is netfilter and `0.13 CPU-s/GiB` is bypassing Linux IPv4 forwarding) are confirmed, as are anti-spoofing safety and `#8212` `conntrack -D` teardown. **Downgraded because:** (1) **Typical desktop impact is inflated** by grouping VoIP (~0.005% core), games (~0.01% core), and 4K QUIC video (~0.16% core at 20 Mbit/s) with a sustained 500 Mbit/s unaggregated UDP workload (~3–4% of one host core, and a small fraction of Xen HVM `netback`/`netfront` per-packet cost). (2) **Proposed `qubes-nmhook` fix violates Brief Invariants 2 & 4 (immediate firewall / fail-closed behaviour) in `sys-net`**: live netns reproduction proves offloaded `@qubes-accel` flows at `hook ingress` **completely bypass `ip/ip6 qubes custom-forward`** (which `qubes-ipv4.nft:22` deliberately runs *before* `ct state related,established accept`) whenever rules change without an `rt_genid` bump for that family (e.g., IPv4-only NM VPN inside `sys-net` adding an IPv6 leak-block rule in `ip6 qubes custom-forward`, dynamic `custom-forward` kill-switches/blocks, or `qubes-setup-dnat-to-ns:116-126` switching `dnat-dns` to fail-closed `drop` when IPv4 DNS is removed for DoH). (3) **Regression description is factually wrong**: hotplugged USB NICs (missing from `devices` because `sys-net` normally only ever attaches `sys-firewall` once at boot) do **not** "just keep the slow path" — they enter **asymmetric `[OFFLOAD]`** (outbound fast-path on `vifX.0`, inbound download slow-path on `usb0`, with conntrack TCP window checks disabled by `IPS_OFFLOAD_BIT`); `/sys/class/net/$1/device` also misclassifies NM Wi-Fi Hotspot/Shared (`ipv4.method=shared`) and bridge/bond slave ports as WAN uplinks. |
| **Minor item 1**: `/run/tor/log` tmpfs growth & `anondate` `cat` | **CONFIRMED** | `anondate:26,288,298` runs `cat /run/tor/log | grep/sed` on the 13 MB tmpfs file (`13,042,113 B` live in `sys-whonix`). |
| **Minor item 2**: `firewall.py:137-155,556` blocking `getaddrinfo()` & `:200-235` `conntrack` | **CONFIRMED** | Verified in `qubesagent/firewall.py`. (Unrelated pre-existing bug noted at `firewall.py:251-252`: port ranges compare strings lexicographically, e.g., `'80' <= '443' <= '8080'` evaluates `False`). |
| **Checked / No-Problem Claim (Offloads)**: Offloads disabled *only* by lab script `update-live-qubes-via-sysnet.sh` | **CONFIRMED-WITH-CORRECTIONS (Partially Refuted for `sys-whonix`)** | True for Qubes core (`sys-net`, `sys-firewall`, Fedora/Debian AppVMs): `update-live-qubes-via-sysnet.sh:36,40,42` explicitly turned offloads off in the lab. **False for `sys-whonix`**: upstream `qubes-whonix` (`usr/lib/qubes-whonix/init/network-proxy-setup:59`, run at every gateway boot by `qubes-whonix-network.service`) unconditionally runs `/sbin/ethtool -K eth0 sg off`, which forces **SG, IPv4/IPv6 TSO, and GSO off** on `sys-whonix` `eth0` in every production Qubes 4.3 install (verified live in `sys-whonix`: `scatter-gather: off`, `tx-tcp-segmentation: off [requested on]`, `generic-segmentation-offload: off [requested on]`, while `gro: on` proves the lab script never touched `sys-whonix`). Also, real-hardware `disp4869` has **4 vCPUs, 4 RX queues (`rx-0..3`), and 2 TX queues (`tx-0..1`)**, not "2 netfront queues (= vCPUs)". |

---

## Detailed Adversarial Verification by Finding

### Finding 1 — `sys-whonix`: the `sdwdate` "preparation" retry loop while Tor is not connected
**Verdict: `CONFIRMED-WITH-CORRECTIONS`**

#### a. Code & Upstream Status Verification
All cited source lines in `/srv/qubes-lab/runs/perf-broad-20261208/src/whonix/` and `src/qubes-mgmt-salt-dom0-virtual-machines` were opened and verified:
- `sdwdate/usr/lib/python3/dist-packages/sdwdate/sdwdate.py:48,51,190-271,824-826,1063-1110`: `PREPARATION_SLEEP_MIN_SECONDS = 3`, `PREPARATION_SLEEP_MAX_SECONDS = 10`. While `onion-time-pre-script` returns non-zero, `preparation()` loops indefinitely, resetting sleep to 3 s whenever `joint_message != previous_messsage` (`:238,270`) and incrementing by 1 s up to 10 s while output is byte-identical (`:215-216,242`). After `preparation()` returns `True`, `main()` runs `sdwdate_fetch_loop()` once and unconditionally enters `wait_sleep()` (`:819-880`), sleeping `secrets.choice(range(3600, 10800))` (60–180 minutes) in a single blocking `time.sleep()` even if fetching failed (`:740,757,1105`).
- `helper-scripts/usr/libexec/helper-scripts/onion-time-pre-script:481-550` & `tor_bootstrap_check.bsh:89-235`: On a Gateway without a built circuit, each iteration invokes 6 `privleap` actions sequentially via `timeout --kill-after=5s 10s leaprun <action>`: `tor-dormant-check` (`:122`), `tor-circuit-established-check` (`:170`), `tor-bootstrap-check` (`:146`), `tor-consensus-valid-after` (`:204`), `tor-consensus-valid-until` (`:225`), and `tor-circuit-built-check` (`:196`, from `determine_circuit_confirmed` at `onion-time-pre-script:459`, running `tor_circuit_built_check.py` which calls `controller.new_circuit(purpose="general", await_build=True, timeout=8.0)`).
- `privleap/usr/libexec/privleap/shim.py:86-100,150-151`, `etc/pam.d/privleapd`, `usr/lib/python3/dist-packages/privleap/privleapd.py:1021,1079,1151`: Each `leaprun` call spawns a Python `leaprun` client and a Python `shim.py` process that runs a full PAM account + credential + session open/close stack (`common-account`, `common-session-noninteractive`, invoking `unix_chkpwd` and `pam-tmpdir-helper`) before spawning the target Python/stem helper, logging 3 `INFO` lines in `privleapd`.
- `security-misc/usr/share/pam-configs/umask-security-misc#security-misc-shared:6,8`: `pam_succeed_if.so uid eq 0` and `uid ne 0` lack `quiet`, emitting 4 PAM log lines per session (2 on `open_session`, 2 on `close_session`).
- `anon-gw-anonymizer-config/etc/torrc.d/60_network.conf:40`: `Log notice file /run/tor/log` causes Tor to append `[notice] New control connection opened.` on every control port connection.
- `sdwdate-gui/usr/lib/python3/dist-packages/sdwdate_gui/sdwdate_gui_client.py:60,81-86,94-98,153,442-466,578-597`: Watches `/run/tor` with `pyinotify.IN_MODIFY`, firing `tor_status_changed()` -> `tor_status.tor_status()` on every write to `/run/tor/log`.
- `qubes-mgmt-salt-dom0-virtual-machines/qvm/sys-whonix.sls:37`: `autostart: true` is the Qubes 4.3 default for `sys-whonix`.
- `QubesOS/qubes-issues#11013` verified via GitHub API: open, labels `['C: Whonix', 'P: default', 'diagnosed', 'waiting for upstream', 'affects-4.3', 'community template']`.
- `debug-kicksecure` check: grepping all 23 repos in `src/whonix/` confirms `/run/qubes-service/debug-kicksecure` is only referenced in `helper-scripts/usr/libexec/helper-scripts/debug-kicksecure-enabled:13` and `usability-misc/usr/lib/systemd/system/check-user-slice-on-shutdown.service:6`, so it does not cause or amplify this loop.

#### b. Special Attention (1): Live Tor Status, Working-Tor Behaviour, Current Stable Packages & Backoff Security
1. **Is the waste conditional on Tor failing to bootstrap, and is Tor bootstrapped right now in the lab `sys-whonix`?**
   - Read-only check in live `sys-whonix` confirms Tor is **not** bootstrapped right now (and never bootstrapped since boot on 2026-12-05 15:49):
     ```text
     $ su -s /bin/bash sdwdate -c "timeout 5 leaprun tor-bootstrap-check; timeout 5 leaprun tor-circuit-established-check"
     WARN BOOTSTRAP PROGRESS=10 TAG=conn_done SUMMARY="Connected to a relay" WARNING="unexpected eof while reading" REASON=TLS_ERROR COUNT=273 RECOMMENDATION=warn HOSTID="E6161DD961CBB382B59EFA78252BC2827C469265" HOSTADDR="137.74.115.63:443"
     0
     ```
     `/run/tor/log` (`13,042,113` bytes) shows `273 connections have failed` (`161` in `SSLv3/TLS write client hello`, `112` in `SSL state error`, `0 circuits open`).
   - Live steady-state journal inspection (`02:10:19`, no `qvm-run` activity) confirms each single `privleap` action produces **16–21 journal lines**: 3 `privleapd`, 2 `pam_unix`, 4 `pam_succeed_if`, 5 `audit` (`USER_ACCT`, `CRED_REFR`, `USER_START`, `USER_END`, `CRED_DISP`), 1–5 `kernel: audit:` (partially suppressed by `kauditd_printk_skb`), plus 2 `sdwdate-gui` lines (`tor_status was called.` / `tor_status status: tor_enabled`) in `user-1000.journal`.
2. **What happens with a working Tor connection? Does polling stop after `sdwdate` success?**
   - **For `sdwdate` itself: YES.** Once Tor finishes bootstrapping (typically 10–45 s after network connectivity; during those 10–45 s the 3 s loop runs normally), `tor-circuit-built-check` exits `0`, `onion-time-pre-script` exits `0` (`onion-time-pre-script:540-546`), `sdwdate` fetches time from 3 `.onion` pools and enters `wait_sleep()` (`sdwdate.py:824-880`), blocking in `time.sleep()` for **60–180 minutes** with zero wakeups. `sdwdate-start-anondate-set-file-watcher` blocks idle in `inotifywait`.
   - **Correction to `netvm.md` ("nothing once Tor is connected"):** Two of the wasteful mechanisms do **not** turn off after `sdwdate` succeeds:
     - `sdwdate-gui-client` keeps its `IN_MODIFY` watch on `/run/tor` active permanently; every `[notice]`/`[warn]` line Tor writes to `/run/tor/log` during normal connected operation (such as `[notice] New control connection opened.` whenever a connected `anon-whonix` workstation's `sdwdate`, Tor Browser, or `systemcheck` connects through `onion-grater`, plus circuit/stream/guard warnings and 6 h heartbeats) still wakes `sdwdate-gui-client` and writes 2 lines to `user-1000.journal`.
     - `security-misc`'s non-`quiet` `pam_succeed_if.so` still writes 4 useless lines on every PAM session in every Whonix/Kicksecure VM (`qrexec`, `sudo`, `privleap`).
     Their steady-state frequency with working Tor is low (~a few times per hour instead of ~0.5–0.65/s), so CPU/IO impact becomes negligible, which is worth stating accurately.
3. **Do current Kicksecure/Whonix stable packages already fix part of it?**
   - Installed in lab `sys-whonix`: `sdwdate 3:28.5-1`, `helper-scripts 3:52.6-1`, `privleap 3:5.9-1`, `sdwdate-gui 1:14.8-1`, `tor-control-panel 1:8.3-1`.
   - Verified in current upstream (`helper-scripts` `3:55.8-1` / stable `3:55.4`, `tor-control-panel` `1:8.8`):
     - `onion-time-pre-script:243-248` (`redact_bootstrap_retry_count`) strips `COUNT=[0-9]+` so Tor retry counter increments during early bootstrap failures no longer hold `sdwdate` at its 3 s floor instead of reaching the 10 s ceiling. (Note: in the 2.4-day-old lab `sys-whonix`, Tor had already backed off its own relay connection attempts to ~1/hour at `COUNT=273`, so the lab measurement was *already* running mostly at the 10 s ceiling; on a newly booted offline laptop where Tor increments `COUNT=` every few seconds, old `3:52.6` was actually ~2x *worse* than the 2.4-day lab snapshot!).
     - `onion-time-pre-script:390-434` (`anondate_request_min_interval_seconds="60"`) rate-limits `anondate-set` triggers from every ~10–12 s to once per 60 s.
     - `tor-control-panel` 1:8.8 eliminated the `tor_enabled_check` bash child spawn inside `tor_status()`.
   - What remains unfixed in current stable & master: all 6 `privleap` actions per ~12.5 s iteration (`~0.48 actions/s`), the full PAM + audit session per action, the 4 `pam_succeed_if` lines, and `sdwdate-gui`'s `IN_MODIFY` watch on `/run/tor`. Thus `netvm.md`'s model in 1.4 (~half of CPU/forks removed, core 6-action polling loop still active) is well-founded and honestly labeled as a model.
   - **Additional regression hazard in upstream master**: `tor-control-panel` master (`1:8.9-1`, commit `a1a7f74` -> `1c65cc0`) deleted `tor_status.py` (replacing it with Qt6 `TcplTorMonitor` in `tor_status_watcher.py`), while `sdwdate-gui` master (`1:15.8-1`, `3b69460`) still executes `from tor_control_panel import tor_status` at `sdwdate_gui_client.py:153` whenever `/usr/bin/tor-control-panel` exists — which will crash `sdwdate-gui-client` with `ImportError` once `1:8.9` is installed unless coordinated.
4. **Security critique of Proposed Fix 1.5 #3 (exponential backoff of `sdwdate` ceiling up to 60 s):**
   - `netvm.md` argues: *"worst-case extra delay before sdwdate notices that Tor became usable: up to 50 s (Tor bootstrap progress changes the output and resets the interval to 3 s immediately, so the delay only applies to the first change after a long outage) ... Time-sync semantics stay the same"*.
   - **Factual & security correction:**
     1. `sdwdate.py:242` blocks inside `time.sleep(preparation_sleep_seconds)`. Output changes cannot interrupt an in-progress 60 s sleep. If Wi-Fi connects 1 s into a 60 s sleep and Tor finishes bootstrapping with cached descriptors in 3 s (`t = 4 s`), `sdwdate` does **not** wake up until `t = 60 s` (and if Tor is at e.g. `PROGRESS=85` at `t = 60 s`, `sdwdate` resets to 3 s and only sees readiness at `t = 63 s`).
     2. **Clock-skew / anonymity window in default `whonix-firewall` mode (`full`)**: `whonix-firewall/etc/whonix_firewall.d/30_whonix_gateway_default.conf:300` defaults to `firewall_mode="full"` (fail-open with respect to `sdwdate`). Once Tor circuits come up at `t = 4 s`, connected `anon-whonix` workstations can immediately send application traffic over Tor for up to **~56 seconds** before `sdwdate` even begins fetching `.onion` time — widening the window during which a skewed clock leaks via protocol/application timestamps or TLS validity behavior.
     3. **Availability regression after laptop suspend/resume (`timesync-fail-closed`)**: `sdwdate/usr/libexec/sdwdate/suspend-pre:99` explicitly sets `firewall_mode="timesync-fail-closed"`, blocking all workstation SOCKS/transproxy traffic until `sdwdate` creates `/run/sdwdate/first_success` (`whonix-firewall/usr/libexec/whonix-firewall/firewall-restarter:55`). If a user resumes a laptop and takes >2 minutes to authenticate to a captive portal or select Wi-Fi, `sdwdate` has already backed off to 60 s, leaving all Whonix workstation traffic dead for up to ~50 extra seconds after Tor is 100% connected.
     4. **Delayed `anondate-set` clock self-repair**: When Tor *cannot* bootstrap specifically because the gateway clock is outside consensus/cert validity, `onion-time-pre-script` triggers `anondate-set` to jump the clock forward from Tor's `[warn] Certificate ... lifetime` log lines. Backing `sdwdate` off to 60 s on top of `anondate_request_min_interval_seconds=60` delays clock self-repair after first network contact by up to 60 s.
     5. **Better fix without this security/UX trade-off**:Fixes 1.5 #1 (`sdwdate-gui` watch mask), #2 (`pam_succeed_if` `quiet`), and #4 (combining the 6 control queries into one `privleap` action — or replacing polling with a persistent Tor ControlPort `SETEVENTS STATUS_CLIENT` listener, as `tor_status_watcher.py` already does in `tor-control-panel` 1:8.9) eliminate >90% of the CPU/journal waste **without** extending the unsynchronized-clock window beyond 3–10 s (and <0.1 s if event-driven).

---

### Finding 2 — `journald` write amplification in long-running qubes ("~40 KiB written per log line")
**Verdict: `CONFIRMED-WITH-CORRECTIONS`**

#### a. Plausible Mechanism vs Lab/Whonix Measurement Artifact (Special Attention 2)
We checked all journald configs, mount options, VM dirty writeback parameters, journal file headers, and per-second `/proc/<journald>/io` + `/proc/diskstats` counters live (read-only) in `sys-whonix`, `sys-firewall`, and real-hardware `disp4869`:
- **Not a lab or Whonix config artifact:**
  - In `sys-whonix`, `/etc/systemd/journald.conf` has all compile-time defaults (`#Storage=auto`, `#Compress=yes`, `#Seal=yes`, `#SyncIntervalSec=5m`); drop-ins are only `/usr/lib/systemd/journald.conf.d/30_security-misc.conf` (`ForwardToWall=no`) and Debian's `/usr/lib/systemd/journald.conf.d/syslog.conf` (`ForwardToSyslog=yes`, with `/run/systemd/journal/syslog` absent -> `ENOENT`, zero disk writes).
  - Because `/var/log/journal` exists on `/dev/xvda3` (`ext4 rw,noatime,discard`) in **both** Debian/Whonix and Fedora 44 (verified locally on real-hardware `disp4869` and lab `sys-firewall`), `Storage=auto` writes persistently to the VM's root snapshot LV (`qubes_dom0-vm--pool-sys--whonix--root--snap`, `dm-63` in dom0).
  - The lab-only kernelopt `systemd.journald.forward_to_console=1 systemd.journald.max_level_console=debug` writes formatted text to `/dev/console` (`hvc0`), which is accounted in `/proc/225/io` `wchar` (**only `16,116 B` in 15 s = `1.05 KiB/s` for 184 entries**), **not** `write_bytes` (`2,097,152 B` in the same 15 s) and **not** `xvda3`. (It *does* inflate `journald`/`khvcd` CPU in the guest and `xenconsoled` writes in dom0, which `netvm.md` properly separated.)
- **Exact mechanism verified via journal headers & 1 Hz `/proc/225/io` trace:**
  - `journalctl --header` on `sys-whonix`'s active `system.journal` (`8 MiB` arena, `COMPRESSED-ZSTD KEYED-HASH COMPACT`) shows `Data hash table size: 233016` bytes (**57 pages** per file, x2 for `system.journal` + `user-1000.journal` = **114 hash-table pages**), `5,332` `Data objects`, and `2,348` `Entry array objects` (`210,166` objects across `72 MiB` in `user-1000.journal`).
  - Appending one entry updates page 0 (header), 1–2 sequential tail pages, SipHash buckets across the 57-page `data_hash_table` for newly created `FIELD=VALUE` objects (`_PID=...`, `_SOURCE_REALTIME_TIMESTAMP=...`, unique `MESSAGE=...`), and both the `DataObject` header page and tail `EntryArrayObject` page for each of ~25–35 attached metadata fields (`_BOOT_ID`, `_MACHINE_ID`, `PRIORITY`, `_UID`, `_SYSTEMD_UNIT`, etc.) scattered across the 8–72 MiB arena.
  - In Linux (`mm/page-writeback.c:account_page_dirtied`), `MAP_SHARED` page faults add `4096` bytes to `ioac.write_bytes` **only on the first modification after a page was cleaned by writeback** (`dirty_expire_centisecs = 3000`, `dirty_writeback_centisecs = 500`).
  - Our live 1 Hz sample in `sys-whonix` caught this exact writeback sawtooth in action:
    ```text
    t= 1s: d_write_bytes=       0 (   0.0 KiB) d_wchar=    0 xvda3_ios=425 xvda3_bytes=28770304
    t= 3s: d_write_bytes= 3923968 (3832.0 KiB) d_wchar=  633 xvda3_ios=  0 xvda3_bytes=       0
    t= 4s: d_write_bytes= 3063808 (2992.0 KiB) d_wchar= 2508 xvda3_ios=  0 xvda3_bytes=       0
    t= 5s: d_write_bytes= 1306624 (1276.0 KiB) d_wchar=  892 xvda3_ios=  2 xvda3_bytes=   32768
    t= 6s: d_write_bytes= 2707456 (2644.0 KiB) d_wchar= 2227 xvda3_ios=  0 xvda3_bytes=       0
    t= 7s: d_write_bytes= 1544192 (1508.0 KiB) d_wchar= 1687 xvda3_ios=  0 xvda3_bytes=       0
    t= 8s: d_write_bytes= 1052672 (1028.0 KiB) d_wchar= 2640 xvda3_ios=  0 xvda3_bytes=       0
    t= 9s: d_write_bytes=    4096 (   4.0 KiB) d_wchar=  650 xvda3_ios=  0 xvda3_bytes=       0
    t=10s: d_write_bytes=       0 (   0.0 KiB) d_wchar= 2340 xvda3_ios=  0 xvda3_bytes=       0
    ```
    Immediately after writeback cleaned the mapping (`t=1s`), ~95 log lines (`t=3..8s`) re-dirtied **13,284 KiB** (`3,321` pages ≈ **140 KiB/line**); then at `t=10s`, **~25 more log lines (`d_wchar = 2340 B`) dirtied `0.0 KiB`** because the hot working-set pages were already dirty!

#### b. Required Corrections to `netvm.md` Section 2
1. **Write amplification is sublinear (working-set per 30 s writeback window), NOT a constant "~40 KiB per log line" / "proportional to the log rate":**
   - Because common field `DataObject` / `EntryArrayObject` / hash-table pages are dirtied once per 30 s cycle regardless of whether they are hit 1 time or 50 times in that 30 s window, KiB-per-entry *rises* at lower rates (already visible between `resA2-old.txt` at 3.0 entries/s -> 48.3 KiB/entry and `sys-whonix` at 13.7 entries/s -> 41.7 KiB/entry) and *falls* at higher burst rates. Consequently, `netvm.md` 1.4's linear projection (`8.5 entries/s * 42 KiB = 350 KiB/s`) likely overstates the disk-write reduction from partial rate cuts alone; stopping the periodic loop (or silencing `sdwdate-gui` completely so `user-1000.journal` stops being dirtied at all!) matters much more than a 35% line-rate cut.
2. **Quiet NetVM impact was overestimated by 12x despite already being measured in the baseline:**
   - `netvm.md` Section 2 states: *"lab sys-firewall logs 90 entries per 10 min (estimated ~6 KiB/s, ~0.5 GiB/day), sys-net 25 per 10 min (~2 KiB/s). Estimates, not measured."*
   - In fact, `notes/lab-idle-baseline-20261208-0010.txt` **did** measure `xvda3` directly (and `sys-firewall` does have persistent `/var/log/journal` with `2,125` entries this boot): `sys-firewall` `xvda3` wrote **`0.5 KiB/s`** (`0.04 GiB/day`, **12x lower** than `6 KiB/s`) and `sys-net` `xvda3` wrote **`0.9 KiB/s`**.
3. **Not an independent NetVM bug**: Since `netvm.md` rightly declines to recommend volatile journals (`QubesOS/qubes-issues#8832`, RAM trade-off) as a NetVM fix, Section 2 is strictly the disk-IO cost mechanism of Finding 1 rather than a separate actionable NetVM defect.

---

### Finding 3 — `sys-net` and VPN qubes never use the existing flowtable fast path
**Verdict: `DOWNGRADED` (Typical-desktop impact overstated; proposed `qubes-nmhook` fix introduces live `custom-forward` / fail-closed bypasses and asymmetric-offload edge cases)**

#### a. Code Verification (`qubes-core-agent-linux` @ `573c5c057134`)
- `network/vif-route-qubes:122-143,233`: Confirmed. On every `vif` `online`, recreates `table inet qubes-nat-accel` with `flowtable qubes-accel { hook ingress priority filter; devices = { $interfaces }; }` (all interfaces then present in `/proc/sys/net/ipv4/conf/*`) and `meta l4proto { tcp, udp } iifgroup 2 oifgroup 1 flow add @qubes-accel`, then sets `vif` to `group 2`.
- `network/setup-ip:42,99` & `network/udev-qubes-network.rules:2-5`: Confirmed. `group 1` is only ever assigned by `setup-ip`, which udev triggers exclusively for `SUBSYSTEMS=="xen", KERNEL=="eth*", DRIVERS=="vif"`. Physical NICs in `sys-net` (`eth0`, `wlan0`, `wwan0`) and VPN tunnels (`tun*`, `wg*`) stay in `group default` (`0`), verified live in `sys-net` (`eth0: ... group default`, `qubes-accel` slow-path counter `6,104 packets` vs `0` in `sys-firewall`).
- Grep across all of `src/qubes-core-agent-linux` confirms `group 1` (`oifgroup 1`) is not referenced by any other nftables rule or script (`qubes-ipv4.nft`, `qubes-ipv6.nft`, and `qubes-antispoof.nft` only match `iifgroup 2` / `oifgroup 2`).

#### b. Microbenchmark & Typical-Desktop Impact Check (Special Attention 3)
- **Microbenchmark arithmetic (`tmp-netvm/fwdbench.sh`, `notes/netvm-fwdbench-20261208.txt`)**:
  - Sender (`CPU 14`) and receiver (`CPU 15`) are connected through `nvp-rtr` via `veth` pairs on the non-nested AWS host (`m8i.8xlarge`, Granite Rapids, Linux 7.0). Because `veth` xmit runs router `NET_RX_SOFTIRQ` synchronously on the transmitting CPU, `nvp-cpu.py` summing busy jiffies on CPUs 14 + 15 does capture router forwarding CPU.
  - Measuring `vif` `rx_packets` + `tx_packets` on the exact `fwdbench.sh` topology (`offl off` turns GRO off on `vif99.0` while leaving GRO on at `nvp-srv`'s `s0`) yields `46,469` forward data packets + `2,590` reverse ACK packets per 64 MiB = **`784,944` forwarded packets/GiB**.
  - Mean `nogso` total CPU: `2.247 CPU-s/GiB` (no flowtable) vs `1.520 CPU-s/GiB` (flowtable) = **`0.727 CPU-s/GiB` (`0.93 µs/packet`)**, matching `netvm.md`'s `~0.7 CPU-s/GiB` / `~0.95 µs/pkt`.
  - **Caveat 1**: `reference-no-netfilter nogso` (empty nftables) costs **`1.647 CPU-s/GiB`**, meaning `0.127 CPU-s/GiB` (~17% of the saving) comes from `nf_flow_table` bypassing Linux's normal IPv4 `ip_rcv`/`fib_lookup`/`ip_forward` stack rather than Qubes netfilter overhead (`0.600 CPU-s/GiB` = `0.76 µs/pkt`).
  - **Caveat 2 (GSO/GRO)**: With GSO/GRO enabled (normal TCP traffic), the difference is **`0.08 CPU-s/GiB`** (`0.42` vs `0.34 CPU-s/GiB` at 35–38 Gbit/s — 80 milliseconds of CPU per GiB downloaded!).
- **Typical-desktop impact is inflated:**
  - `netvm.md` groups *"QUIC/HTTP3 video, VoIP, games, WireGuard/OpenVPN carrier packets"* and cites *"At 500 Mbit/s of 1.2-1.5 KB packets that is ~40-45 k packets/s, i.e. ~4 % of one core in sys-net"*.
  - At `0.93 µs/pkt`, realistic desktop UDP rates cost: **VoIP** (50–100 pkt/s) = **`0.005–0.01%` of one core**; **online gaming** (60–128 pkt/s) = **`0.006–0.012%` of one core**; **4K QUIC/HTTP3 streaming** (~20 Mbit/s ≈ 1,700 pkt/s) = **`0.16%` of one core**. Reaching ~3–4% of one core requires continuously saturating a **500 Mbit/s** line with unaggregated UDP (e.g., high-speed WireGuard/QUIC bulk transfers), where HVM `sys-net` Xen `netback`/`netfront` grant-copy + hypercall + PCI NIC interrupt cost dominates total CPU anyway (unmeasured on Qubes/Xen).

#### c. Security & Regression Audit of Proposed `qubes-nmhook` Fix (Special Attention 3)
We ran 6 isolated `ip netns` tests on the AWS host (Linux 7.0) with the exact upstream Qubes nftables ruleset to test every security and edge-case interaction:

1. **Anti-spoofing (`qubes-antispoof.nft` & `qubes-firewall` `prerouting`/`postrouting`) — VERIFIED SAFE:**
   - Software flowtable entries are keyed on exact `(iifindex, l4proto, saddr, daddr, sport, dport)`. When a downstream VM on `vif1.0` sends a packet from a spoofed IP (`10.137.1.99`) even on the exact same port pair as an offloaded flow (`10.137.1.2:40000 -> 203.0.113.5:7777`), it misses `@qubes-accel` and is dropped by `ip qubes antispoof` (`packets 1 drop` verified live).
   - Upstream LAN/Wi-Fi hosts on `eth0`/`wlan0` spoofing `@downstream` IPs (`10.137.x.y`) cannot match any `REPLY` tuple in `@qubes-accel` because `qubes-firewall` `postrouting` (`oifname != "vif*" ip daddr { $CLI } drop`) prevents flows targeting `@downstream` IPs from ever exiting `eth0`/`wlan0` and entering `@qubes-accel`.
2. **`qvm-firewall` rule changes for existing connections (`QubesOS/qubes-issues#8212`, `firewall.py:200-235,638-643`) — VERIFIED SAFE:**
   - `conntrack_get_connections()` (`firewall.py:218-229`) splits `conntrack -L` lines by space and breaks on the first `dport=`, which extracts the original-direction `(proto, dst, dport)` identically whether `[OFFLOAD]` is present or not.
   - Live netns test confirmed that replacing a VM's `qubes-firewall` chain rule with `drop` and running `conntrack -D --src ... --dst ... --proto udp --dport 7000` (`firewall.py:201`) immediately tears down the `[OFFLOAD]` flowtable entry on Linux >= 6.3 (`8212_BLOCKED: timed out`).
3. **Full IPv4 route switch (e.g., NetworkManager VPN `tun0`/`wg0` coming up with new IPv4 routes, or Wi-Fi failover) — ROUTE TEARDOWN VERIFIED:**
   - Live netns test confirmed that adding an IPv4 default route (`0.0.0.0/1` + `128.0.0.0/1` on `tun0`) or WireGuard-style policy route (`ip rule add not fwmark ... table 51820` + `ip route add default dev tun0 table 51820`), or deleting `eth0`'s default route, bumps `rt_genid` in the kernel, causing `dst_check()` inside `nf_flow_offload_ip_hook()` to fail on the very next packet and tear down the offloaded `@qubes-accel` entry back to the slow path.
   - Similarly, on laptop suspend/resume (`qubes-rpc/prepare-suspend:55-83` unbinds PCI NICs and reloads drivers on resume), Linux 7.0's `nf_tables_flowtable_event` (`NETDEV_REGISTER`) automatically re-hooks same-name `eth0`/`wlan0`, and `ARPHRD_NONE` raw-IP WWAN modems (`wwan0`) offload cleanly (`WWAN_OK`, `[OFFLOAD]` verified live).
4. **SECURITY DEFECT 1 — Offloaded flows completely bypass `ip/ip6 qubes custom-forward` on live rule changes (`BRIEF.md` Invariants 2 & 4 violated):**
   - Look at `network/qubes-ipv4.nft:21-26` (and `qubes-ipv6.nft:29-34`):
     ```nft
     chain forward {
        type filter hook forward priority filter; policy accept;
        jump custom-forward
        ct state invalid counter drop
        ct state related,established accept
        oifgroup 2 counter drop
     }
     ```
     Qubes deliberately placed `jump custom-forward` **before** `ct state related,established accept` so that administrator rules, fail-closed scripts, and VPN kill-switches in `custom-forward` apply **immediately to already-established connections** without running `conntrack -D`.
   - With `eth0`/`wlan0` in `group 1`, offloaded flows execute at `hook ingress` and **never traverse `forward` / `custom-forward`** unless `rt_genid` is bumped for that address family!
   - **Concrete NetworkManager-VPN-in-`sys-net` leak scenario**: At boot or Wi-Fi reconnect, `wlan0` comes `up` first (`group 1`), and an IPv6 or dual-stack flow (or persistent UDP/QUIC flow) from `sys-firewall` is offloaded onto `wlan0`. Seconds later, an IPv4-only NetworkManager VPN connects in `sys-net` whose `vpn-up` kill-switch adds `ip6 qubes custom-forward oifname "wlan0" drop` (without modifying IPv6 routes, so IPv6 `rt_genid` is **not** bumped!), or a user/dispatcher script adds a `custom-forward` block rule for specific destinations/interfaces without changing routes. **Result (proven live in our `pbv2` netns test):** the offloaded flow completely ignores `custom-forward` (`drop` rule sees 0 packets) and continues transmitting in cleartext out `wlan0`!
5. **SECURITY DEFECT 2 — Interaction with `qubes-setup-dnat-to-ns` fail-closed DNS drop (`qubes-setup-dnat-to-ns:116-127`):**
   - When IPv4 DNS servers are removed in `sys-net` (the code comment at `:116-118` explicitly notes: *"Maybe IPv6 only environment. Or maybe user wants to enforce DNS-Over-HTTPS. Drop IPv4 DNS requests to qubesdb_dns addresses."*) or changed on `dhcp4-change` without a route change, `qubes-setup-dnat-to-ns` atomically replaces `dnat-dns` with `ip daddr 10.139.1.1 udp/tcp dport 53 drop` without flushing port-53 conntrack entries or bumping `rt_genid`.
   - Live reproduction (`pbv2`): a persistent UDP/53 socket from a downstream client (`10.137.1.2:53000 -> 10.139.1.1:53`, offloaded as `[OFFLOAD]` to old DNS `8.8.8.8:53`) continued reaching `8.8.8.8:53` (`POST-DNS-DROP LEAKED TO OLD DNS 8.8.8.8`) **even after `dnat-dns` was replaced with `drop` AND `custom-forward` explicitly dropped `ip daddr 8.8.8.8`**. (While `nat prerouting` is already first-packet-only in conntrack without flowtable, flowtable additionally defeats any `custom-forward` block on the old DNS server unless conntrack is flushed.)
6. **REGRESSION DEFECT 3 — Misstated behaviour for hotplugged USB NICs & Wi-Fi AP/Bridge interfaces:**
   - `netvm.md` claims interfaces created after the last `vif` online (e.g., USB Ethernet, Thunderbolt dock NIC, late-loaded Wi-Fi) *"are not in the flowtable until the next vif online, they just keep the slow path"*.
   - **Two errors proven in our `pbv6` netns test**:
     1. In `sys-net`, normally only `sys-firewall` is attached (once at boot), so there is **no** subsequent `vif online` event for the rest of the session unless `qubes-nmhook` also updates the flowtable `devices` list.
     2. They do **not** keep the slow path: because `vifX.0` (`iifgroup 2`) *is* in `flowtable devices` while `qubes-nmhook` puts hotplugged `usb0` into `group 1` (`oifgroup 1`), `flow add @qubes-accel` **still triggers and sets `[OFFLOAD]` (`IPS_OFFLOAD_BIT`) on the conntrack entry**! Outbound packets (`vifX.0 -> usb0`) take the ingress fast path, inbound download packets (`usb0 -> vifX.0`, the bulk of desktop traffic!) stay on the slow path (yielding almost no download CPU savings), and `IPS_OFFLOAD_BIT` disables conntrack TCP sequence-window validation on the slow-path reply packets.
   - Finally, testing only `[ -e "/sys/class/net/$1/device" ]` and `driver != vif` in `qubes-nmhook` matches physical Wi-Fi/Ethernet interfaces configured in NetworkManager as a **Wi-Fi Hotspot / Shared LAN (`ipv4.method=shared`)** or enslaved to a bridge/bond, where `group 1` WAN uplink classification is inappropriate.

---

### Special Attention (4) — Claim that Offloads Are Disabled Only by a Lab Script (`update-live-qubes-via-sysnet.sh`)
**Verdict: `CONFIRMED-WITH-CORRECTIONS` (True for Qubes core `sys-net`/`sys-firewall`, FALSE for `sys-whonix`)**

- **Verified for Qubes core (`sys-net`, `sys-firewall`, Fedora/Debian AppVMs):**
  - `/srv/qubes-lab/scripts/update-live-qubes-via-sysnet.sh:36,40,42` indeed loops over all non-`lo` interfaces in lab `dom0`, `sys-net`, and `sys-firewall` and runs `ethtool -K "$i" tx off rx off tso off gso off gro off`. Grepping `src/qubes-core-agent-linux` and `src/qubes-linux-utils` confirms Qubes core does not disable SG/TSO/GSO/GRO.
- **Missed upstream offload disablement in `sys-whonix` (`qubes-whonix`):**
  - Grepping `src/whonix/` uncovered `qubes-whonix/usr/lib/qubes-whonix/init/network-proxy-setup:58-59` (`ExecStart` of `qubes-whonix-network.service`, run on every Whonix-Gateway boot):
    ```bash
    ## TODO: https://phabricator.whonix.org/T857
    /sbin/ethtool -K eth0 sg off || true
    ```
    (Lines `84-85` also disable `sg` and `tx` on dummy `eth1`.)
  - Because `update-live-qubes-via-sysnet.sh` never touched `sys-whonix`, read-only `ethtool -k eth0` inside live `sys-whonix` directly shows the production Qubes 4.3 Whonix-Gateway state:
    ```text
    scatter-gather: off
        tx-scatter-gather: off
    tcp-segmentation-offload: off
        tx-tcp-segmentation: off [requested on]
        tx-tcp6-segmentation: off [requested on]
    generic-segmentation-offload: off [requested on]
    generic-receive-offload: on
    ```
    In Linux `netdev_fix_features()`, turning `scatter-gather` (`NETIF_F_SG`) off **automatically forces IPv4 TSO, IPv6 TSO, and GSO off** on `sys-whonix`'s `eth0` uplink in every default Qubes OS 4.3 installation. While Tor's own user-space crypto dominates at normal Tor speeds, every outbound TLS record burst from Tor over `eth0` (`xen-netfront` -> `sys-firewall` `xen-netback`) is segmented into 1500 B packets in `sys-whonix` instead of using GSO/TSO.
- **Minor real-hardware detail on `disp4869`:**
  - `netvm.md` ("Checked, no problem found") states: *"real-hardware AppVM (this disposable, kernel 7.3.4): rx/tx checksum, SG, TSO, GSO, GRO all on; 2 netfront queues (= vCPUs)"*.
  - Read-only inspection of `disp4869` (`7.3.4-1.qubes.fc41.x86_64`) shows `nproc = 4` (4 vCPUs, not 2), `/sys/class/net/eth0/queues/` has **4 RX queues (`rx-0..3`) and 2 TX queues (`tx-0..1`)** (not "2 netfront queues (= vCPUs)"), and `/usr/sbin/ethtool` is not installed in `disp4869`.
