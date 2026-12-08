# Adversarial verification of `notes/netvm.md` (verifier: fable, 2026-12-08 02:04-02:35 UTC)

Method: re-read every cited source file in `src/`, re-measured read-only in the lab `sys-whonix`, `sys-net`,
`sys-firewall` and dom0 (nothing restarted or reconfigured, no throwaway qube created), re-ran the reviewer's
microbenchmark, wrote new functional tests of the upstream nft rules in private network namespaces on the AWS
host, and ran two small tests on the real-hardware disposable. Raw output and scripts:
`verify-netvm-fable/` (start with `README.txt` and `EVIDENCE-journald-whonix.txt`).

Evidence tiers used below: **source** (code reading), **lab** (nested Qubes lab, old Whonix packages),
**netns** (plain Linux 7.0 namespaces, not Xen, not Qubes), **hardware** (this Qubes 4.3 disposable, kernel
7.3.4), **model** (arithmetic on top of source).

## Verdict table

| # | Finding in the report | Verdict | Short reason |
|---|---|---|---|
| 1 | sys-whonix: sdwdate retry loop burns CPU and log lines while Tor is not connected | **CONFIRMED-WITH-CORRECTIONS** | Real and still running in the lab, but only measured with July 2026 packages. The model for current stable is wrong in the lab's own state (0.74 privleap actions/s, not 0.48), proposed fix 3 does not work as described, and nobody has reproduced it with current stable. |
| 2 | journald turns each log line into ~40 KiB of disk writes in any long-running qube | **CONFIRMED-WITH-CORRECTIONS** | The number reproduces in sys-whonix and is not a lab artifact, but the stated mechanism is incomplete (whole large page-cache folios are rewritten, kernel 6.16 and later), it does not generalise (5.5-11 KiB per line on real hardware), and 58 GiB/day is 2.3 times the measured long-run average (25.4 GiB/day). |
| 3 | sys-net never uses the flowtable fast path; put physical NICs in group 1 | **DOWNGRADED** | Source facts are right. Benefit is negligible on a typical desktop and unmeasured on Xen. The security argument misses two real behaviour changes (runtime `custom-forward` rules, TCP window checking) and the fact that Qubes re-creates every NIC on each suspend. |
| 4a | Offloads are off only because of a lab script | **CONFIRMED-WITH-CORRECTIONS** | True for sys-net and sys-firewall. Not true for sys-whonix: Whonix's own start-up script runs `ethtool -K eth0 sg off`. The report missed this. |
| 4b | The dom0 `pkill -P 1 -x sleep` did not affect other sessions | **CONFIRMED (cannot be fully proven)** | No trace of collateral damage; the only processes it can hit are `sleep`s that had already lost their parent. |
| minor | `/run/tor/log` growth; blocking `getaddrinfo()` in qubes-firewall; conntrack -D per connection | **CONFIRMED** (source, low impact) | Checked against `firewall.py:137-155,200-235,556` and the live log size (12,963,033 bytes). |

---

## 1. sys-whonix retry loop

### What I confirmed
- **Tor in the lab is not bootstrapped right now.** `/run/tor/log` contains only `Bootstrapped 0% / 5% / 10%
  (conn_done)` from Dec 05 15:49; sdwdate status is `busy / Preparation not done yet`.
- **The loop is live** (lab, 02:08-02:30): 14.07 journal entries/s, 16.6 forks/s, 24.8 % of 2 vCPUs busy. The
  report's 13.67 / 15.66 / 24.3 % reproduce. Journal arithmetic in the report adds up (3.92 + 3.27 + 2.30 + 1.96 +
  1.33 + 0.90 = 13.68).
- Code citations are accurate: `sdwdate.py:48,51,190-271,824-826`; `onion-time-pre-script:243,390,481-541`;
  `tor_bootstrap_check.bsh:89-104,122,146,170,196,204,225`; `privleap/etc/pam.d/privleapd`;
  `security-misc ... umask-security-misc#security-misc-shared:6,8`; `60_network.conf:40`;
  `sdwdate_gui_client.py:94,442-466,578-597`; `tor_status.py` in tag 8.8-1 prints two lines and reads only torrc.
- The four `pam_succeed_if` lines per PAM session are visible in the live journal (two at open, two at close).
- Package versions: lab and Kicksecure `trixie` (Release 2026-11-28) are as the report says. One omission: the lab
  has **tor-control-panel 1:8.3**, which has no `tor_status.py` at all.
- QubesOS/qubes-issues#11013 is open with labels `diagnosed`, `waiting for upstream`; the quotes are accurate.
  The Whonix forum thread 23450 does end on 2026-09-07 with "Can't reproduce ... I'm using trixie-developers".
- `sys-whonix` has `autostart: true` (`sys-whonix.sls:37`, and `qvm-prefs` in the lab).

### Is the waste really conditional on Tor not being connected?
- **Source: yes.** `preparation()` returns on exit code 0 and the main loop then sleeps 60-180 minutes
  (`sdwdate.py:824-832`). Nothing else in the loop is periodic.
- **Live: UNVERIFIABLE.** Tor cannot connect in the lab, so the steady state after a successful time sync was not
  observed by the reviewer or by me. "Nothing once Tor is connected" is a source-only statement and should be
  labelled that way. A small remainder exists by design: sdwdate-gui still reacts to every Tor log line.

### Corrections
1. **The live numbers describe July 2026 packages, not current Qubes-Whonix.** The lab template fails the
   "latest + security-testing" rule. The report says so, but the ranked summary still leads with 24 % CPU and
   701 KiB/s. Those must not be read as the behaviour of an updated system.
2. **Part of the 24 % is lab overhead.** /proc/stat split: user 14.2, system 3.2, **irq 6.5**, softirq 0.5,
   steal 0.4 (percent of 2 vCPUs). The irq share comes with nested virtualisation and the lab-only console
   forwarding. User + system (17.4 % of 2 vCPUs) matches the per-process sum in the report.
3. **The old loop makes 8 privleap actions per iteration, not 6.** In 120 s: circuit-established 36/2, bootstrap
   36/2, the other four 18/2 each = 72 actions, 9 iterations, one every 13.3 s (0.60 actions/s). The lab is already
   at the 10 s ceiling.
4. **The model for current stable is wrong for the state the lab is in.** With an expired or missing consensus the
   script ends in `anondate_use` (`onion-time-pre-script:549`). Its output is "Running 'anondate-set' ..." once
   per 60 s and "Skipping 'anondate-set' request ..." otherwise (`:430-439`). Each change of text resets sdwdate's
   interval to 3 s (`sdwdate.py:270`). Replaying the loop logic gives **7.4 iterations/min = 0.74 privleap
   actions/s**, not the report's 0.48, and more than the 0.60/s measured with the old packages. An expired
   consensus is the normal case for "laptop booted offline" (a consensus is valid for 3 hours).
   Consequence: "current stable removes roughly half of the waste" is not supported for privleap actions or journal
   volume (about 13 entries/s by the report's own 15-per-action figure, not 8.5). What stable does remove is the
   anondate-set run in every iteration and the `tor_enabled_check` spawns. Tier: model.
5. **Proposed fix 3 does not deliver "6x fewer iterations".** With the same Running/Skipping alternation,
   doubling up to 60 s gives 4.98 iterations/min (0.50 actions/s). It only reaches about 1 iteration/min if the
   rate-limit line stops counting as a change. Tier: model.
6. **Status for current stable is "unverified, possibly fixed", not "about half remains".** The only test with
   newer packages is the Whonix developer's, and he could not reproduce it.

### Security review of the four proposed fixes
- Fix 1 (inotify mask): safe. Status is a function of torrc content and `exists(/run/tor/tor.pid)` only.
- Fix 2 (`quiet`): safe. The umask decision is unchanged and the kernel audit records for each session stay.
- Fix 3 (back-off): no time-sync weakening; sdwdate still starts only after a confirmed circuit. **But the
  report misses an availability cost:** whonix-gateway-firewall stays in `timesync-fail-closed` until sdwdate's
  first success (`whonix-gateway-firewall:376-404`), so workstations get no Tor until then. Polling up to 50 s
  later delays that by up to 50 s after the network comes back. Fail-closed is kept, only opening is later. A
  cleaner design is to wait for Tor's `STATUS_CLIENT` control-port events instead of polling (my suggestion,
  untested).
- Fix 4 (one combined action): safe if the combined action returns no more than the six do today.
- All four are inside the gateway qube; dom0 is untouched.

---

## 2. journald write amplification

### What I confirmed
- **It reproduces** (lab sys-whonix, 60 s): journald `write_bytes` 768 KiB/s for 812 lines = **56.8 KiB per line**;
  the block device saw 386 KiB/s in the same minute.
- **It is not a measurement artifact.** journald runs with defaults (only `ForwardToWall=no`,
  `ForwardToSyslog=yes`; rsyslog inactive; no `Storage=` or sync override). `forward_to_console` writes to the
  console, not to disk. Counters since boot agree with each other: journald 64.27e6 KiB, `xvda3` 64.94e6 KiB,
  `nr_written` 64.5e6 KiB. journald causes about 99 % of all root-volume writes in sys-whonix.

### Corrections
1. **58 GiB/day is overstated 2.3 times.** It extrapolates one 60 s window. Since boot: 61.9 GiB in 2.443 days =
   **25.4 GiB/day** (307.7 KiB/s), 11.4 entries/s, **26.7 KiB per entry**. My own 60 s window differed from the
   reviewer's by a factor of 2 at the block layer, so single windows are not a basis for daily figures.
2. **The mechanism is incomplete.** It is not "several 4 KiB pages per line". The journal files sit in the page
   cache as large folios (79 % of mapped pages; sizes 16, 64 and 128 KiB, the read-ahead ramp up to
   `read_ahead_kb=128`). ext4 supports these since Linux 6.16; the lab qube runs 6.18.64. A write through `mmap`
   into any 4 KiB of a large folio marks the whole folio dirty and the whole folio is written back. Snapshot:
   524 dirty folios = 7370 pages = 29.5 MB, average dirty folio 56 KiB.
3. **Mechanism confirmed on real hardware** (kernel 7.3.4, ext4, `foliotest.py`): one byte written through mmap
   costs 125.7 KiB when the page cache was filled by read-ahead, 4.0 KiB when filled by single-page faults.
4. **"Any long-running qube" does not hold.** On the real-hardware Fedora 44 disposable journald wrote **5.5 KiB
   per line** (one process) and **11.1 KiB per line** (new process per line); only 7.5 % of its journal pages were
   in large folios. The 40 KiB figure is a sys-whonix value; the sys-firewall and sys-net estimates built on it
   (6 and 2 KiB/s) are upper bounds, not estimates.
5. Not determined: what fills the journal's page cache with large folios in sys-whonix (journald's own faults or
   readers such as `journalctl`). The reviewer's and my `journalctl` calls may have added to it.

### Fix and security
Agree with the report: reduce the log sources, and leave the volatile-journal question to #8832. The root cause
is a kernel and journald interaction, so it is worth reporting to the Qubes kernel maintainers and systemd as
well. No security property changes.

---

## 3. Flowtable fast path for physical NICs in sys-net

### What I confirmed
- Source: `vif-route-qubes:122-140` (rule `iifgroup 2 oifgroup 1 flow add`), group 1 only in `setup-ip:42,99`,
  group 2 at `vif-route-qubes:233`, no other rule tests group 1. Lab: sys-net `eth0` is `group default`.
- Issue #6062 asked for "all interfaces, not just ones provided by QubesOS, so that NetVMs and route-based VPNs
  benefit"; the implementing commit 28b95535c gives no reason for the restriction. So this looks like an
  oversight, not a deliberate security choice. No upstream discussion found.
- The microbenchmark reproduces: 1.10 vs 1.88 CPU-s/GiB for MTU-size packets in my re-run (difference 0.78; the
  report has 0.70), no difference with aggregated packets. Arithmetic is right (0.70 s / 741,535 packets = 0.94 µs).

### Corrections to evidence and impact
1. **The lab counter comparison (5720 vs 317 packets) proves nothing.** The table and its counter are re-created
   each time a vif comes online; sys-firewall's counter read 0 when I looked because `vif242.0` had just appeared.
2. **The benchmark does not support a per-packet saving in a real sys-net.** It is veth in namespaces: no Xen
   netback copy, no NIC driver, TCP upload only, no UDP. Its "no flowtable" row deletes the whole table, while a
   real sys-net keeps the ingress hook and the rule. The report states the tier honestly; the 4 % figure is still
   an extrapolation.
3. **Typical-desktop impact is negligible, not "small".** 4 % of a core needs 500 Mbit/s of non-aggregated
   packets. A 25 Mbit/s video stream is about 2,000 packets/s, i.e. about 0.2 % of one core at 0.95 µs each.

### Security checks (netns, upstream rule files, Linux 7.0)
| Question | Result |
|---|---|
| Can a fast-pathed flow bypass anti-spoofing? | **No.** A second vif forging the first qube's address with the exact 5-tuple: 48 of 48 dropped by `antispoof`, 0 reached the server (T7). |
| Does `qvm-firewall` still cut existing connections (#8212)? | **Yes.** After the rule change plus `conntrack -D` (what `firewall.py:200-204` runs) the offloaded flow stops: 480 -> 15 -> 0 kB/s, same as the slow path (T1). |
| Does a stale fast-path entry keep using the old uplink after a route change (VPN up, uplink change)? | **No.** After `ip route replace` or `ip rule add` the old uplink carried 1-2 more packets, same as the slow path (T5, T5b). |
| NIC re-created with the same name | Hook is re-attached by name and flows are fully offloaded (T4). Tested on Linux 7.0 only. |
| NIC missing from the device list | Half offloaded (flagged `[OFFLOAD]`, one direction still on the slow path), connection works and `conntrack -D` still cuts it (T3). Not "they just keep the slow path". |
| DNS DNAT | Not tested. By source the NAT mapping belongs to the conntrack entry in both paths, so no difference is expected. |
| Wi-Fi interfaces | Not tested anywhere (none in the lab or in namespaces). |
| NetworkManager VPN inside sys-net | `tun*`/`wg*` have no `device` link, so they stay on the slow path; VPN up changes routes, covered by T5. |

### Two behaviour changes the report's security argument misses
1. **Rules added to `custom-forward` at run time stop affecting running connections (T6).** Slow path (sys-net
   today): a new `drop` rule cuts the connection at once (480 -> 14 -> 0 kB/s, rule counter 15). Fast path
   (proposal): the connection continues at 480 kB/s and the rule counter stays 0. The chain is documented as
   reserved for users, and brief invariant 4 says firewall rules must apply immediately. sys-firewall already
   behaves this way since R4.2; the proposal would extend it to sys-net.
2. **conntrack's TCP window check no longer applies to offloaded flows (TD).** Forged segments with the right
   addresses and ports but arbitrary sequence numbers, sent from the uplink side: slow path forwarded 12 of 48,
   fast path 48 of 48. Because sys-firewall already fast-paths, sys-net is today the only hop that does this
   check for traffic coming from the LAN. Minor defence in depth only: the attacker must know the 4-tuple and the
   destination qube's TCP stack still validates.

### Regression the report understates
`prepare-suspend:53-73` unbinds the driver of **every real PCI device** on each S3 suspend. So every physical NIC
(not only "USB Ethernet, recreated Wi-Fi") is destroyed and re-created on every resume, with its group back to 0.
The dispatcher hook would restore the group, and the flowtable then depends on the kernel re-attaching the hook
by name (T4, Linux 7.0 only). This must be tested on the shipped 6.18 qube kernel with a real NIC before proposing.

### Why DOWNGRADED
The proposal has never run on Xen or on a physical NIC (the lab sys-net uplink is a netfront device). Its benefit
on a desktop is at the noise level, and it changes two observable properties in the least trusted qube. Treat it
as an optional idea for upstream discussion, not as a finding with a demonstrated gain.

---

## 4. Lab-script and housekeeping claims

### 4a. Offloads
- Confirmed: `update-live-qubes-via-sysnet.sh:34-42` runs `ethtool -K ... tx off rx off tso off gso off gro off`
  in dom0, sys-net and sys-firewall. The upstream agent contains no `ethtool` call. The real-hardware disposable
  has rxcsum, txcsum, SG, TSO, GSO and GRO all on (read with ETHTOOL ioctls).
- **Missed by the report:** lab sys-whonix has scatter-gather and TSO off, GSO "off [requested on]" and GRO on.
  That is not the lab script's pattern. `qubes-whonix/usr/lib/qubes-whonix/init/network-proxy-setup:59` runs
  `/sbin/ethtool -K eth0 sg off` with a `TODO` pointing at an old ticket (T857). So an up-to-date Whonix gateway
  on Qubes segments all TCP itself. Tier: source + lab. Impact unmeasured and probably small (Tor throughput is
  low). No security impact demonstrated.
- Small inaccuracy: "2 netfront queues (= vCPUs)". This disposable has 4 vCPUs and 2 transmit queues.

### 4b. `pkill -P 1 -x sleep` in dom0
- It can only kill `sleep` processes whose parent is PID 1. A `sleep` inside a running script has the script as
  parent and is not matched. Example still running: another session's `bash -c 'while pgrep -f qrx-bench-dom0
  ...; sleep 30'` loop.
- No dom0 unit starts `/usr/bin/sleep`, `systemctl --failed` is empty, and the journal for 00:30-02:10 has no
  terminated-unit or `sleep` entries.
- What cannot be excluded after the fact: a session that deliberately left a bare `sleep` behind as a timer or
  marker would have seen it end early. No sign of that. The command was broader than it needed to be.

---

## What the report should change before anything is published
1. Lead finding 1 with "measured with July 2026 Whonix packages; unverified with current stable; a Whonix
   developer could not reproduce it with newer packages".
2. Replace the current-stable model with the 0.74 actions/s case, or state both cases, and fix proposal 3.
3. Replace "58 GiB/day" by the measured 25.4 GiB/day and describe the large-folio mechanism; drop "any
   long-running qube" or add the real-hardware 5.5-11 KiB per line.
4. Move the flowtable item out of the ranked findings, or add the two behaviour changes and the suspend case.
5. Add the Whonix `sg off` line as a low-impact observation.
