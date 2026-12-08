# Area `netvm`: wasted CPU, disk writes and forwarding cost in network-providing qubes

Reviewer: netvm subagent, 2026-12-08. Scope: sys-net (HVM + stubdomain), sys-firewall (PVH disposable),
sys-whonix (Whonix-Gateway 18), VPN qubes (forum guide patterns only).

Code reviewed (current upstream):
- `src/qubes-core-agent-linux` @ 573c5c0 (2026-11-29): `network/` (vif-route-qubes, setup-ip, qubes-*.nft,
  qubes-setup-dnat-to-ns, qubes-nmhook, udev rules), `qubesagent/firewall.py`.
- `src/qubes-core-admin` @ 73933dd (`qubes/vm/mix/net.py`), `src/qubes-core-admin-addon-whonix` @ cc2b368.
- Whonix/Kicksecure: the copies in `/srv/qubes-lab/repos/` were stale (11 of 13 behind upstream), so fresh
  shallow clones are in `src/whonix/`: sdwdate 8bc75a5, helper-scripts 12ff216, privleap f78dcfd,
  sdwdate-gui 3b69460, tor-control-panel 1c65cc0, security-misc 3e4f1da, anon-gw-anonymizer-config d498a4a,
  whonix-firewall 919cbd6, qubes-whonix f4176a7, onion-grater 347c8f0, msgcollector 1bce9db,
  timesanitycheck 78a15a7, usability-misc (all 2026-12-03/04).
- Released packages: Kicksecure `trixie` repository (Release dated 2026-11-28) has sdwdate 3:29.6,
  sdwdate-gui 1:15.7, privleap 3:7.1, helper-scripts 3:55.4, tor-control-panel 1:8.8,
  anon-connection-wizard 1:11.5 (now an empty transitional package). The lab template `whonix-gateway-18`
  (built 2026-07-02) still runs sdwdate 3:28.5, sdwdate-gui 1:14.8, privleap 3:5.9, helper-scripts 3:52.6,
  anon-connection-wizard 1:11.4, so the lab sys-whonix is NOT up to date. Every sys-whonix number below says
  which package set it was measured with.

## Ranked summary

| # | Where | Plain-English problem | How it was shown | Typical impact | Minimal fix (owner) |
|---|-------|-----------------------|------------------|----------------|---------------------|
| 1 | sys-whonix (Whonix/Kicksecure code, not Qubes core) | While Tor cannot connect (laptop offline, captive portal, Tor blocked), sdwdate re-checks Tor every 3-10 s. Each check runs 6 privileged helper actions, each a new PAM session plus 2-3 Python interpreters, and each action leaves about 15 journal lines. | Live lab with the lab template's older packages: 24 % of 2 vCPUs busy, 15.7 new processes/s, 13.7 journal lines/s, 701 KiB/s written to the root volume. Current stable packages: source reading plus a model (the live re-test could not finish, lab saturated): about half of the cost remains. | Continuous CPU and SSD writes for as long as sys-whonix (autostart by default) runs without a working Tor connection; nothing once Tor is connected. Known as QubesOS/qubes-issues#11013 (open, "waiting for upstream"). | Stop sdwdate-gui reacting to Tor log writes; `quiet` on two PAM lines; back off longer while nothing changes; do the 6 checks in one action (all Whonix/Kicksecure) |
| 2 | Any long-running qube, worst in sys-whonix | journald turns each log line into about 40 KiB of disk writes (memory-mapped journal pages rewritten every ~30 s); in an AppVM these writes go to the root snapshot that is thrown away at shutdown | Live lab: journald dirtied 571 KiB/s for 13.7 lines/s; dom0 saw the same ~670 KiB/s on the sys-whonix root LV | Scales with log rate; ~58 GiB/day in case 1, negligible for quiet qubes | Fix the noisy sources (case 1). Volatile journal is already discussed in QubesOS/qubes-issues#8832 (trade-off: RAM) |
| 3 | sys-net (and VPN qubes) | The existing nftables flowtable fast path is only used for traffic leaving via a Qubes uplink (`group 1`). In sys-net the real NIC stays in group 0, so every forwarded packet walks the full netfilter path. | Live lab: sys-net uplink in `group default`, slow-path counter 5720 packets vs 317 in sys-firewall. Microbenchmark of the upstream ruleset (non-nested Linux 7.0, netns): MTU-size packets cost 2.24 vs 1.54 CPU-s/GiB without/with flowtable; no difference with GSO/GRO aggregates. | ~1 µs extra CPU per non-aggregated packet (UDP/QUIC, VPN). Small for TCP bulk. | Put physical uplinks into group 1 in sys-net (NetworkManager hook). VPN tunnels: leave as is unless kill-switch semantics are reviewed. |

Everything else checked in the NetVM control plane and data plane is event-driven or already optimized; see
"Checked, no problem found". Two experiments that would have measured the Xen PV forwarding cost could not
run because the shared lab was CPU-saturated by other sessions (details at the end).

---

## 1. sys-whonix: the sdwdate "preparation" retry loop while Tor is not connected

### 1.1 What the code does (current upstream / current stable)
- `src/whonix/sdwdate/usr/lib/python3/dist-packages/sdwdate/sdwdate.py:48,51`: retry interval floor 3 s,
  ceiling 10 s. `:190-271`: while preparation fails, run `onion-time-pre-script` (`:218`), sleep
  3..10 s (`:242`, `:271`), repeat forever. The interval drops back to 3 s whenever the script's output text
  changes. Only after success does sdwdate sleep 60-180 min (`:824-826`).
- `src/whonix/helper-scripts/usr/libexec/helper-scripts/onion-time-pre-script:481-541` (`te_pe_tb_check`)
  calls, on a gateway that has no Tor circuit, six privleap actions per run through
  `tor_bootstrap_check.bsh:89-104` (`timeout 10s leaprun <action>`): `tor-dormant-check` (:122),
  `tor-circuit-established-check` (:170), `tor-bootstrap-check` (:146), `tor-consensus-valid-after` (:204),
  `tor-consensus-valid-until` (:225), `tor-circuit-built-check` (:196).
- Each action: a `leaprun` Python process (caller side), then privleapd starts
  `src/whonix/privleap/usr/libexec/privleap/shim.py` (Python) which opens a full PAM session
  (`shim.py:86,90,99,150`; `etc/pam.d/privleapd` includes common-account/common-session-noninteractive),
  which spawns `unix_chkpwd` and `pam-tmpdir-helper`, then runs the action (another Python 3 process that
  imports stem and opens a Tor control connection). privleapd logs 3 INFO lines per action
  (`privleapd.py:1079,1151,1021`).
- Every PAM session logs 4 extra lines because
  `src/whonix/security-misc/usr/share/pam-configs/umask-security-misc#security-misc-shared:6,8` use
  `pam_succeed_if.so uid eq 0` / `uid ne 0` without `quiet`, plus ~5 kernel audit records
  (USER_ACCT, CRED_REFR, USER_START, USER_END, CRED_DISP), part of them duplicated as `kernel: audit:` printk.
- Every Tor control connection makes Tor log `[notice] New control connection opened.` into `/run/tor/log`
  (`src/whonix/anon-gw-anonymizer-config/etc/torrc.d/60_network.conf:40`, `Log notice file /run/tor/log`).
- `src/whonix/sdwdate-gui/usr/lib/python3/dist-packages/sdwdate_gui/sdwdate_gui_client.py:60,94,579,596`
  watches the whole `/run/tor` directory with `IN_MODIFY`, so every Tor log line triggers
  `tor_status_changed()` (`:442-466`), which calls `tor_status.tor_status()`; in the released
  tor-control-panel 1:8.8 that function `print()`s two lines ("tor_status was called." and the status) to
  the journal. Its result depends only on the torrc file and on whether `/run/tor/tor.pid` exists, so log
  writes can never change it. (In tor-control-panel master, `tor_status.py` was deleted on 2026-10-18 in
  "WIP port to Qt 6" while sdwdate-gui master still does `from tor_control_panel import tor_status`
  (`sdwdate_gui_client.py:153`); the released 1:8.8 package still ships the module, so the released pair
  behaves as described.)
- Already improved upstream and in current stable (not in the lab template): anondate-set requests are
  rate-limited to one per 60 s (`onion-time-pre-script:390`, released in helper-scripts 3:55.4), the Tor
  retry COUNT is redacted so the output no longer changes on every Tor retry (`:243`), and
  `tor_status()` no longer spawns the `tor_enabled_check` bash script (tor-control-panel 1:8.8).

### 1.2 Live lab evidence (sys-whonix, template packages: sdwdate 3:28.5, privleap 3:5.9, helper-scripts 3:52.6, sdwdate-gui 1:14.8)
Tor in the lab cannot reach the network (`/run/tor/log`: "Problem bootstrapping. Stuck at 10% (conn_done) ...
272 connections have failed ... died in state handshaking (TLS)"), consensus from 2026-12-03. So the lab
sys-whonix has been in this state since it booted (2026-12-05 15:49). Measurements taken 00:15-00:35, before
the lab became saturated by other sessions, as root, read-only:
- CPU (60 s, /proc): 24.3 % of 2 vCPUs busy. CPU of reaped children per parent: privleapd 13.7 % of one vCPU,
  `sdwdate-start-anondate-set-file-watcher` 11.5 %, sdwdate 4.4 %, sdwdate-gui-client 1.3 %, journald 0.7 %,
  meminfo-writer 0.33 %, tor 0.25 % (the measuring script itself 2.7 %).
- Process creation: 15.66 forks/s. New processes per minute: tor_enabled_check 53 (sdwdate-gui), leaprun 36,
  shim.py 40, tor_consensus_valid-*.py 34, anondate-get 26, anondate 26, pam-tmpdir-helper 17, unix_chkpwd 13,
  anondate-set 10 (about every 6-10 s in this old version), ...
- Journal (10 quiet minutes, 23:00-23:10, no qrexec sessions): 13.67 entries/s: PAM lines from shim.py 3.92/s,
  audit 3.27/s, sdwdate-gui 2.30/s, privleapd 1.96/s (0.65 actions/s), anondate-set watcher 1.33/s,
  kernel audit printk 0.90/s. That is ~15 journal entries per privleap action.
- Disk: `xvda3` (root snapshot) 701 KiB/s, 10.3 writes/s; journald `write_bytes` 571 KiB/s; dom0 baseline shows
  the same ~670 KiB/s on the sys-whonix root LV (dm-63 = `qubes_dom0-vm--pool-sys--whonix--root--snap`),
  plus dm-crypt work in dom0. Current boot journal is
  1.3 GiB after 2.4 days.
- `/run/tor/log` (tmpfs, i.e. RAM) 12.7 MB, growing 84 B/s, 99.9 % of its lines are "New control connection
  opened".
- Long-term: `xl list` CPU time of sys-whonix 134,303 s after ~203,000 s uptime (66 % of one vCPU on average;
  includes a period when the whole lab was CPU-saturated).

### 1.3 Is this lab-only?
- The Tor failure is a lab condition, but it is exactly the user scenario of QubesOS/qubes-issues#11013
  ("Sys-whonix has extreme CPU usage before internet connection", open, labelled `diagnosed`,
  `waiting for upstream`; a Qubes developer reproduced it with `qvm-prefs sys-whonix netvm ''` and saw
  2-23 % after start-up, processes `tor_bootstrap_check.py`, `tor_consensus_valid_after.py`,
  `tor-circuit-established-check`). The Whonix forum thread (forums.whonix.org/t/23450) ended on
  2026-09-07 with "can't reproduce ... possibly fixed in trixie-developers".
- sys-whonix has `autostart: true` in `qubes-mgmt-salt-dom0-virtual-machines/qvm/sys-whonix.sls:37`, so it
  runs at every boot for users who created it, whether or not they use Tor that day.
- Lab-only factors: `systemd.journald.forward_to_console=1` adds console (hvc) interrupts in the qube and
  xenconsoled log writes in dom0, but not the root-volume writes; the absolute CPU % is inflated by nested
  virtualization (process creation and page faults are expensive). Counts (actions, processes, journal lines,
  bytes written) are not inflated. `service.debug-kicksecure` is set on the lab template and sys-whonix; it is
  only read by a shutdown-time unit (`usability-misc` check-user-slice-on-shutdown) and does not affect this
  loop.

### 1.4 Current stable packages: what is left (model, not measured)
Attempted live re-test: one throwaway AppVM `pb-net-1` on whonix-gateway-18, planned as "measure with template
packages, install the 7 current-stable .debs from local files, measure again". It booted once (01:35), but
qrexec calls timed out under the lab saturation; with `netvm ''` (the reproduction suggested in #11013) the
lab template's sdwdate unit was skipped by its `ExecCondition` (`has_netvm_on_qubes`, journal: "Skipped due
to 'exec-condition'"), so the CPU in that state came
from the one-off boot-time `systemcheck` run; after attaching sys-firewall the qube was so starved
(56 % irq + 30 % steal) that the loop ran at a fifth of its normal rate; a reboot with Qubes-default
kernelopts did not finish booting within 300 s. The qube was removed. Raw output:
`notes/netvm-whonix-a2-20261208.txt`. One usable data point from it: journald dirtied 145 KiB/s for
3.0 entries/s (~48 KiB per entry) in a journal only 10 minutes old, so the amplification in section 2 is not
caused by the 1.3 GiB journal of the long-running sys-whonix.

Model for current stable (counts from 1.2, structure from the current code in 1.1):
- privleap actions: onion-time-pre-script still makes 6 per iteration (~0.48 actions/s at the 10 s
  ceiling plus ~2.5 s run time, as measured); anondate's own actions drop from ~0.17/s to at most one
  anondate-set run per 60 s.
- Journal: ~0.48 x 15 + ~1 (sdwdate-gui, two lines per Tor control connection) + ~0.3 = about 8.5 entries/s
  instead of 13.7; at ~42 KiB per entry that is ~350 KiB/s, ~30 GiB/day.
- CPU (lab scale): privleapd children ~10 % of one vCPU (was 13.7 %), sdwdate 4.4 % (unchanged),
  anondate ~2 % (was 11.5 %), sdwdate-gui ~0.3 % (was 1.3 %): ~17 % instead of ~31 %.
- Hardware-independent counts per iteration (every ~12 s): 6 PAM sessions, ~18 Python interpreter
  starts, ~6 Tor control connections, ~90 journal entries.
So the upstream changes made so far remove roughly half of the waste; the part caused by the polling design
remains. Unverified live with the current stable packages.

### 1.5 Proposed minimal fixes (all inside the Whonix/Kicksecure packages; nothing in dom0)
1. sdwdate-gui (`sdwdate_gui_client.py:578-597`): watch `/run/tor` with `IN_CREATE | IN_DELETE |
   IN_MOVED_FROM | IN_MOVED_TO` only (keep `IN_MODIFY` for `/usr/local/etc/torrc.d` and
   `/run/sdwdate/status`), and drop the two `print()` calls in `tor_status()` (tor-control-panel). The status
   shown cannot change, because it is computed from torrc content and the existence of `tor.pid`, which still
   generate create/delete/modify events on the paths that keep being watched. Removes one Python call and two
   journal lines per Tor control connection.
2. security-misc: add `quiet` to both `pam_succeed_if.so` lines (`umask-security-misc#security-misc-shared:6,8`).
   Removes 4 journal lines per PAM session in every Kicksecure/Whonix qube (privleap actions, qrexec calls,
   sudo). The umask decision is unchanged.
3. sdwdate (`sdwdate.py:48,51,215-216,238-242,270-271`): keep the 3 s floor whenever the output changes, but let the ceiling
   grow while it stays unchanged (for example double up to 60 s). Effect: 6x fewer iterations in the stuck
   state; worst-case extra delay before sdwdate notices that Tor became usable: up to 50 s (Tor bootstrap
   progress changes the output and resets the interval to 3 s immediately, so the delay only applies to the
   first change after a long outage).
4. helper-scripts + privleap: one privleap action that returns all six Tor facts from one control connection
   (one PAM session, one Python start on each side) instead of six. Bigger change; worth it because the PAM
   session and the Python start-ups are most of the cost.

Security argument: all changes are inside the gateway qube (invariant 3); dom0 handling is unchanged. Tor,
whonix-firewall, privleap authorization (which account may run which action) and the stream isolation
settings are untouched. Time-sync semantics stay the same (sdwdate still refuses to proceed until Tor
reports a circuit; only the polling interval while waiting changes). privleap keeps logging each privileged
action; the `quiet` option only suppresses the evaluation lines of a uid test that selects a umask, which
carry no security information. sdwdate-gui still shows Tor running/stopped/disabled correctly.
Regression risk: low for 1 and 2; 3 changes responsiveness after long outages (acceptable trade-off, can be
capped lower); 4 needs care with action timeouts (`timeout 10s` per call today).
Upstream status: QubesOS/qubes-issues#11013 (open, waiting for upstream). No Whonix fix for items 1-4 found in
the current master branches.

## 2. journald write amplification in long-running qubes
- What happens: journald appends entries to memory-mapped files and updates hash tables and per-field entry
  arrays scattered over the file. The kernel writes a dirty page back ~30 s after it was first dirtied, and
  journald dirties the same pages again with the next entries, so every log line costs several 4 KiB page
  writes. Measured in sys-whonix: 571 KiB/s of pages dirtied by journald (`/proc/225/io write_bytes`) for
  13.7 entries/s, i.e. about 40 KiB of writes per entry, while the journal file grew only by its 8 MiB
  preallocation steps. Block layer: 701 KiB/s and 10.3 writes/s on xvda3.
- Why it matters in Qubes: in AppVMs and disposables `/var/log/journal` is on the root snapshot, which is
  discarded at shutdown, so the persistence buys nothing across reboots while every write goes through dom0's
  blkback, dm-thin and dm-crypt to the SSD.
- The same ratio was seen in a freshly booted throwaway gateway whose journal was 10 minutes old (145 KiB/s
  dirtied for 3.0 entries/s, ~48 KiB per entry), so it is not caused by a large journal file.
- Impact: proportional to the log rate. ~58 GiB/day for case 1 as measured (~30 GiB/day estimated with the
  current stable packages). For quiet qubes it is small: lab sys-firewall logs 90 entries per 10 min
  (estimated ~6 KiB/s, ~0.5 GiB/day), sys-net 25 per 10 min (~2 KiB/s). Estimates, not measured.
- Fix: reduce noisy log sources (case 1). Making the journal volatile in client qubes is already proposed in
  QubesOS/qubes-issues#8832 (open); this measurement is a data point for that discussion, but it trades RAM for
  SSD writes (journald RuntimeMaxUse defaults to 10 % of /run), so I do not recommend it as a NetVM-specific
  change.
- Security: no change proposed beyond case 1. Logs stay where they are.

## 3. sys-net and VPN qubes never use the existing flowtable fast path
- Code: `network/vif-route-qubes:122-140` creates `table inet qubes-nat-accel` with a software flowtable on all
  interfaces and offloads a flow only when `iifgroup 2 oifgroup 1`. Group 2 is set on vifs
  (`vif-route-qubes:233`); group 1 is set only by `network/setup-ip:42,99`, i.e. only on a Qubes netfront
  uplink (udev rule `udev-qubes-network.rules` matches `DRIVERS=="vif"`). No code sets group 1 on a physical
  NIC, a Wi-Fi interface, `tun*` or `wg*`, so in sys-net and in VPN qubes the rule never matches and every
  forwarded packet goes through prerouting/raw antispoof, conntrack, the `qubes` and `qubes-firewall` forward
  chains, the accel chain's `counter`, NAT and the qubes-firewall postrouting check.
- Live lab (read-only): sys-net `eth0: group default`, sys-firewall `eth0: group 1`. Counter on the accel
  chain (packets that took the slow path): sys-net 5720 packets / 5.15 MB, sys-firewall 317 packets / 56 KB
  for the same lab traffic. (The lab sys-net uplink is a netfront without Qubes IP config instead of a PCI
  NIC; the conclusion for real hardware rests on the source reading above.)
- Microbenchmark (AWS host, non-nested Linux 7.0, three network namespaces, upstream `qubes-ipv4.nft`,
  `qubes-antispoof.nft`, the `firewall.py` tables and the `vif-route-qubes` flowtable copied verbatim; one TCP
  stream, sender and receiver pinned to idle CPUs; 512 MiB x 3 per row; raw output in
  `notes/netvm-fwdbench-20261208.txt`):

  | Forwarding path | 64 KiB GSO/GRO aggregates | 1500-byte packets (GSO/GRO off) |
  |---|---|---|
  | Qubes ruleset + flowtable (sys-firewall today) | 0.34 CPU-s/GiB, 38 Gbit/s | 1.54 CPU-s/GiB, 8.3 Gbit/s |
  | Qubes ruleset, no flowtable (sys-net, VPN today) | 0.42 CPU-s/GiB, 35 Gbit/s | 2.24 CPU-s/GiB, 4.9 Gbit/s |
  | No netfilter at all (reference only) | 0.34 CPU-s/GiB, 38 Gbit/s | 1.64 CPU-s/GiB, 7.7 Gbit/s |

  The slow path costs ~0.7 CPU-s/GiB more for MTU-size packets (~0.95 µs per packet on this CPU), almost all
  in softirq on the forwarding CPU; the flowtable recovers all of it. With aggregated TCP the difference is
  within noise.
- Typical-desktop impact: small for TCP downloads (NIC GRO and netfront GSO aggregate), noticeable for
  per-packet traffic that is not aggregated when forwarded: QUIC/HTTP3 video, VoIP, games, WireGuard/OpenVPN
  carrier packets. At 500 Mbit/s of 1.2-1.5 KB packets that is ~40-45 k packets/s, i.e. ~4 % of one core in
  sys-net. On top of this, every packet still pays the Xen netfront/netback cost, which I could not measure
  (see end), so the relative saving inside a real Qubes netvm is smaller than in the table. Unverified on
  real hardware.
- Minimal fix: in sys-net, give the physical uplink group 1, e.g. in `network/qubes-nmhook` (installed as a
  NetworkManager dispatcher script, already handles `up`) add `ip link set dev "$1" group 1` when
  `/sys/class/net/$1/device` exists and the driver is not `vif` (physical Ethernet/Wi-Fi only; tun, wg and
  veth devices have no `device` link). Physical NICs normally exist before the first vif comes online, so
  they are already in the flowtable device list. Group 1 is referenced by no other rule (`qubes-*.nft` only
  test group 2), so the change only affects the flowtable decision. Do not change VPN qubes by default.
- Security argument: the fast path only carries flows that were already accepted by the complete ruleset
  (antispoof, qubes-firewall per-qube chains, custom-forward); this is the same mechanism sys-firewall uses
  since R4.2. Antispoof is not bypassed: a flow entry is keyed by input interface and 5-tuple, so a packet
  with a different (spoofed) source address does not match it and takes the slow path, where antispoof drops
  it. Blocking established connections with `qvm-firewall` keeps working because deleting the
  conntrack entry tears the offloaded flow down (QubesOS/qubes-issues#8212, kernel fix in 6.3 and stable
  backports). In sys-net the qubes-firewall rules only apply to directly attached qubes (normally only
  sys-firewall). No dom0 change. VPN qubes are excluded because guides implement kill switches as forward-chain
  rules and route changes; offloading there needs a separate review.
- Regression risk: interfaces created after the last vif came online (USB Ethernet, recreated Wi-Fi) are not
  in the flowtable until the next vif online, they just keep the slow path; IPsec policy users are already
  warned in QubesOS/qubes-issues#6062. Upstream: no issue found for "sys-net not accelerated".

## Minor items (low impact, noted for completeness)
- `/run/tor/log` grows without limit in tmpfs (12.7 MB of RAM after 2.4 days in the stuck state, mostly
  "New control connection opened"), and `anondate --tor-cert-lifetime-valid/--tor-cert-valid-after`
  (`helper-scripts/usr/sbin/anondate:26,288,298`) `cat` the whole file on some paths. Fixing case 1 removes
  most of the growth.
- `qubesagent/firewall.py:137-155,556`: `dsthost` rules are resolved with a blocking `getaddrinfo()` inside
  the single qubesdb event loop. With DNS unreachable, each such rule can block rule application for every
  other qube for the resolver timeout (fail-closed: those qubes have no network meanwhile). Latency edge case,
  source reading only, no CPU waste; no upstream issue found.
- `firewall.py:200-235`: on each rule change it runs `conntrack -L` and one `conntrack -D` process per
  connection that must be dropped. Rare event; fine.

## Checked, no problem found
- qubes-firewall (`firewall.py:344-405`): purely event-driven (`qdb.read_watch()`), no timers, no periodic DNS
  re-resolution, per-qube rebuild only for the qube whose rules changed (full rebuild only on SIGHUP).
- vif-route-qubes, vif-qubes-nat.sh, setup-ip, qubes-setup-dnat-to-ns, qubes-nmhook, udev rules: run only on
  vif online/offline or NetworkManager events.
- nftables structure: antispoof uses sets (`qubes-antispoof.nft`, O(1) lookups); the per-qube firewall chains
  are reached only by the first packet of a connection (`ct state established,related accept` comes first);
  ruleset 295 lines in the lab sys-firewall; no `queue`/NFQUEUE rule, nothing sends packets to user space.
- Offloads: real-hardware AppVM (this disposable, kernel 7.3.4): rx/tx checksum, SG, TSO, GSO, GRO all on;
  2 netfront queues (= vCPUs); qdisc mq with fq_codel. In the lab, sys-net and sys-firewall have TSO/GSO/GRO
  off only because `/srv/qubes-lab/scripts/update-live-qubes-via-sysnet.sh:34-42` turns them off; lab
  throughput is therefore not representative.
- sys-net and sys-firewall idle control plane (lab): sys-firewall 90 journal entries per 10 min, sys-net 25;
  timers are daily/weekly only (logrotate, unbound-anchor, fstrim, raid-check, tmpfiles-clean;
  qubes-sync-time every 6 h, qubes-update-check 5 min after boot then every 2 days); NetworkManager, ModemManager, systemd-homed,
  systemd-resolved, tinyproxy idle; the sys-net stubdomain used 0.0-0.1 CPU-s per 10 s.
- meminfo-writer share (covered by another reviewer): sys-firewall idle 0.47 % of one vCPU of ~1.7 % total
  (about a quarter of its idle CPU, ~10 wakeups/s); sys-whonix 0.40 % (negligible next to case 1); sys-net
  does not run it (PCI device, no memory balancing).
- Whonix control plane besides case 1: whonix-firewall-restarter and the anondate file watcher are
  inotify-driven; onion-grater idle; `torified-updates-proxy-check` loops (1 s) only in TemplateVMs while
  updating. core-admin-addon-whonix only sets tags/features at VM creation (the `gui-events-max-delay=100`
  it sets for workstations is an anti-fingerprinting feature and must stay).
- Conntrack sizing: lab sys-firewall `nf_conntrack_max=3584` (sized at boot from the 500 MB initial memory),
  established timeout 5 days. Not a CPU issue; heavy P2P use could fill it. Unverified, not pursued.

## VPN qubes (popular forum guides, pattern notes only, no live test)
Most-viewed networking guides (forum.qubes-os.org, guides category sorted by views): "Wireguard VPN setup (4.2
and 4.3)" 38k, "VLESS obfuscation VPN" 28k, "Configuring a ProxyVM VPN Gateway" 27k, "Mullvad VPN App 4.3"
24k, "ProtonVPN App 4.2" 21k, "PSA: using a VPN under Qubes for Dummies" 18k, "sys-dns" 13k, IVPN App 4.2.
Patterns relevant to wasted CPU (unverified):
- Vendor GUI apps (Mullvad/Proton/IVPN) keep an Electron or Qt tray app plus a daemon running in the VPN
  qube; a CLI or NetworkManager/wg-quick setup avoids that.
- Forwarded traffic leaves through `wg0`/`tun0` (group 0), so it never uses the flowtable (finding 3); the
  per-packet netfilter cost is still small next to OpenVPN's user-space crypto.
- DNS redirection in these guides reuses `qubes-setup-dnat-to-ns`/NetworkManager hooks, which are event-driven.

## Lab observations that are not attributed to Qubes
- From ~00:50 the shared lab was CPU-saturated by other sessions' throwaway qubes (all 10 pCPUs busy; sys-net,
  sys-firewall, sys-usb each at ~1 vCPU). During that time: qrexec calls to sys-firewall timed out, two vif
  attachments to sys-firewall failed (`libxl ... unable to add device ... backend/vif/225/0 - rc -9`, also for
  another session's disposable), new qubes did not boot within 5 minutes, and privleapd in sys-whonix entered a
  restart loop (`start operation timed out`, 18 restarts, WatchdogSec=10s). The privleapd behaviour under CPU
  starvation may deserve a Whonix look, but it was only seen in a saturated nested lab.
- Because of that, the planned measurement of CPU per GiB through Xen netfront/netback (two throwaway qubes)
  was not done (a single-qube netns variant `pb-net-2` also did not boot within 6 minutes and was removed);
  the forwarding-cost table above is a non-nested Linux microbenchmark of the ruleset only.
- The lab sys-whonix mirrors its whole journal to dom0 through the lab-only `forward_to_console` kernelopts:
  `/var/log/xen/console/guest-sys-whonix.log` is 184 MB after 2.4 days. Lab artifact, not a Qubes default.
- Housekeeping note: while aborting my own experiment script in dom0 I ran `pkill -P 1 -x sleep`, which also
  kills any other orphaned `sleep` process re-parented to init. Scripts that still run keep their `sleep`
  children, so no other session should be affected, but it is recorded here. All throwaway qubes
  (`pb-net-1`, `pb-net-2`) are removed, `/tmp/netvm-perf` in dom0 is deleted, the AWS netns benchmark
  left no namespaces behind.

## Evidence index
- Baseline: `notes/lab-idle-baseline-20261208-0010.txt`. Forwarding microbenchmark raw output:
  `notes/netvm-fwdbench-20261208.txt` (script `tmp-netvm/fwdbench.sh`). Experiment A2 raw output:
  `notes/netvm-whonix-a2-20261208.txt`.
- Scripts used for the sys-whonix measurements: `tmp-netvm/m.py` (forks, per-parent child CPU, journal rates,
  disk) and the read-only commands quoted above.
