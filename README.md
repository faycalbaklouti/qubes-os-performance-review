# Qubes OS 4.3 desktop performance review — wasted CPU, memory and time, and fixes that keep every security property

**What this is:** a broad, evidence-based review (2026-12-08) of where a typical Qubes OS 4.3 desktop wastes CPU,
memory, disk writes and time — dom0 daemons and tray widgets, memory balancing, the GUI and audio paths, qrexec and
file copy, qube and disposable start-up, network qubes (sys-net, sys-firewall, sys-whonix), Xen/kernel/storage,
updates and backups — plus tested patches for the issues that held up.

Mirrored on Radicle as `rad:z2Cyy9U6DyAZXiftzJ2iU27uij2MA` ([ops/radicle.md](ops/radicle.md)).

**The rule for every proposal:** no change to any security guarantee or to the Qubes security model. dom0 keeps
treating everything from qubes as untrusted, no new parsing of qube data in dom0, no new channel between qubes
(including cache/timing channels), and no security feature is switched off (SMT off, mitigations, page scrubbing,
stubdomains, firewall, colored borders, update notifications...). Every finding and every patch was attacked by two
two independent adversarial reviewers from different model families, often in
several rounds; ideas that failed are listed in section 4 with the reason.

**Status (2026-12-11):** the review is finished. Sixteen PRs from it went upstream from 2026-12-09 to 2026-12-11,
all ready for review (links, and the reason each remaining patch waits, are in
[`PATCHES-INDEX.md`](PATCHES-INDEX.md#upstream-status)); every patch listed as ready passed its final
review by both reviewers. Five changes were also run on one rented server with Qubes OS 4.3.2 installed on
the hardware ([`bare-metal/`](bare-metal/README.md)). Elsewhere, "real hardware" means read-only measurements or
small benchmarks inside a qube on the author's real Qubes OS 4.3 machine.

## How to read the evidence

| Label | Meaning |
|---|---|
| **REAL HW** | Measured inside a qube on a real Qubes OS 4.3 machine (read-only `/proc`/`sysfs` sampling or a small benchmark). |
| **REAL HW (bare metal, rented server)** | Qubes OS 4.3.2 installed on a rented server, the change installed there and measured against stock ([`bare-metal/`](bare-metal/README.md)). |
| **LAB** | Nested test lab (Qubes OS 4.3.2 inside KVM on AWS). Counts are reliable; CPU times are inflated, and the lab was overloaded by other work part of the time. |
| **MODEL / REPLAY** | Real upstream code driven by recorded real-world input or a simulation (e.g. the qmemman debug log attached to QubesOS/qubes-issues#11121). |
| **UNIT** | Deterministic test that fails on unmodified upstream and passes with the fix. |
| **SOURCE** | Code reading only. |

A model is not a live result, and a patch that only compiles is not a tested fix — the tables say which is which.

---

## 1. Ranked findings — most real-world impact first

| # | What is wasted (plain English) | Who pays | How it was proven | Fix and its state | Security check |
|---|---|---|---|---|---|
| 1 | **Memory balancing moves memory back and forth all the time.** Every ~30 MB change in any qube re-targets every qube, so balloon drivers keep giving memory back and taking it again, and the balancer holds the lock that qube start-up needs most of the time. Root cause: a 0.1 % rounding leftover is counted as imbalance, so the 150 MiB "worth it" threshold shrinks to almost nothing on large machines. | Every running qube and dom0, all the time | REAL HW: one qube saw 106 target changes in 60 s, 3.7 GiB moved for +35 MiB net, its `xen-balloon` thread used 3.8 % of a CPU. Second real machine (the debug log in QubesOS/qubes-issues#11121): 4.3 rebalances/s, 2.2 GiB/s of target movement, 47 % of writes unchanged. | 5-commit series for `main` and `release4.3`: surplus spread at most every 5 s (urgent needs, new qubes and fast growth still immediate), no unchanged writes, no 0.5 s poll, absurd meminfo rejected. REPLAY of the #11121 log: 337 → 17 rebalances, −84 % memory moved, lock held 82 % → 13 %; LAB: 1667 → 0 identical target writes in 5 min; UNIT: 25 failing → 42 passing tests. Three review rounds; both reviewers: ready for a draft PR. REAL HW (bare metal, one rented server, 32 GiB with memory to spare): 1203–1283 → 49 balances per 240 s, `memory/target` writes 13,225–14,108 → 539, no swap-out; a qube growing by 3 GiB never swapped (stock: 4.9 GiB in 5 of 6 tries); 8 of the 10 planned scenarios run: the 7 with pass rules passed, and with memory short the run found no difference between the versions; when a running qube's maximum is raised as it starts growing fast, the PR without a fix wrote its new target later (0.79–0.90 s after the raise; stock: median 0.51 s); the change now includes the fix, and in a rerun (16 repeats per version) it wrote the target after 0.5–0.7 s and the qube fell below its use once (stock: 0.3–0.8 s, twice; without the fix: 0.8–0.9 s, 16 of 16) ([`bare-metal/qmemman/`](bare-metal/qmemman/RESULTS.md), [rerun](bare-metal/qmemman/s3b-rerun/RESULTS.md)). | No new parsing; one or two hostile qubes cannot make it worse than today in practice (measured), and target changes become rarer and coarser (less cross-qube signal). |
| 2 | **Every virtual-disk thread in dom0 wakes up 10 times a second even when its disk is idle** (`xen-blkback` 100 ms timer). | dom0 idle power on every desktop | LAB: 56 ring threads × 9.6/s = 538 wakeups/s = 74 % of dom0's voluntary context switches; 62 % of dom0 wake-up IPIs come from them. REAL HW (seen from inside one qube): that qube alone has 16 such threads in the real dom0 (~150 wakeups/s); a typical desktop ~70 threads, ~700/s. REAL HW (bare metal, dom0 as backend, 80 rings from 17 qubes): 9.62 → 0.020 idle wake-ups per ring per second, plus about 10 per second for the change's one shared resize poll; dom0 context switches 1,938 → 546 per second ([`bare-metal/blkback/`](bare-metal/blkback/RESULTS.md)). | Linux patch series (v3): idle rings sleep until there is work or a grant expires. Builds with `W=1 -Werror`. LAB two-qube tests: 0 idle wakeups (stock 9.6/s per ring), checksummed I/O, grant release within one 100 ms interval of expiry plus the same timer rounding as today, 1536 → 22 wakeups after I/O; hostile frontend, resize, freezer and unload tests passed on v2. Bare metal with dom0 as backend: all functional tests pass with both versions (checksummed I/O, resize, parameter writes, block attach, HVM with stubdomain, memory pressure, hostile reconnects). A send kit for the Linux lists is ready; it needs the author's own sign-off. Not tested: real S3 suspend, a lockdep/KASAN kernel, a run on mainline or 7.3.x (built only). | No change to how requests or grants from qubes are parsed; no extra mapped pages. |
| 3 | **The qube's display driver shares every temporary image with dom0's GUI domain**, not only window contents. GTK3 apps allocate a full-window scratch image per repaint, and each one is grant-allocated, mapped and revoked. | Every GUI qube while windows repaint | REAL HW: one qube's Xorg pushed 100.6 TB through grant allocation in 8.3 days (140 MB/s average); kernel time was 32 % of Xorg's CPU and tracks that churn (R² 0.96). LAB A/B, same work: Xorg CPU −41 %, Xorg kernel time −88 %, grant churn 31 MB/s → 0. | 11-line driver change (grant only window backing pixmaps) with a unit test (15 failures on upstream → 0). Every window type (resized, ARGB, override-redirect, shaped, tray) still gets its shared pixmap. Submitted as QubesOS/qubes-gui-agent-linux#280 after a bare-metal A/B in the qube's real GUI session ([`bare-metal/gui/`](bare-metal/gui/RESULTS.md)): qube Xorg CPU -34 % (terminal) and -42 to -45 % (GTK images), no temporary grant mapping seen, every window kind identical in dom0. Not run: the openQA GUI tests. | Qube-side only; strictly fewer pages shared with the GUI domain. |
| 4 | **Copying files between qubes spends most of its CPU on a byte-at-a-time checksum** (also used by dom0 updates). | Every `qvm-copy`/`qvm-move`, file copy to/from dom0, dom0 updates | REAL HW: today 2.2 (sender) / 2.4 (receiver) CPU-s per GiB; with the fix 1.0 / 1.0 when both ends are patched. | In-tree slicing-by-4 CRC + 64 KiB chunks: identical results in ~300,000 cases and a 4 GiB+ run, 7 deliberate bugs caught, LAB interop with unpatched dom0 and qubes in both directions. Ready. Not shown to make copies finish sooner (CPU only). | The faster slicing-by-8 variant was **rejected**: its lookups by raw data bytes would let another qube learn about the copied data through the shared CPU cache (model, no attack tried). No zlib (new SIMD code on untrusted data in dom0/setuid unpackers). |
| 5 | **Qube and disposable start-up wait for avoidable work.** | Every qube start and every disposable | REAL HW: an obsolete `systemctl daemon-reload` costs 111 ms per boot; the kernel spends 67 ms per boot calibrating against a timer chip Xen guests do not have (~100,000 port reads); the qrexec fork server starts only after autostart. LAB: every disposable waits ~1 s for 2–5 dom0 app-menu runs that do nothing for disposables. | Ready with tests: no daemon-reload (LAB: identical unit states); no app-menu runs for auto-cleanup disposables (UNIT, both reviewers). Dropped after a bare-metal test: starting the qrexec fork server before autostart. The server starts 0.22-0.31 s earlier, but the first window does not appear measurably sooner ([`bare-metal/forkserver/`](bare-metal/forkserver/RESULTS.md)). Kernel one-liner (`calibrate_cpu = xen_tsc_khz`, covers PVH, PV dom0 and the PV stubdomain): applies to 7.3.7/6.18.62/6.6.44, never built. | Qube-side or dom0-internal; no readiness check relaxed; disposables stay fresh. |
| 6 | **Installing a template compresses ~6 GB and immediately decompresses it.** | Every template install/reinstall/upgrade | Microbenchmark on the real code: 167 MB archive unpacked in 0.37 s instead of 6.72 s, same files. | Ready (`rpm2archive -n` + plain `tar`, requires rpm ≥ 4.17; dom0 has 4.20.1). | Signature check before extraction unchanged on every path; it is the only integrity check, before and after. |
| 7 | **The update window's progress output grows with the square of the number of qubes**, and a qube could abort everyone's update run by sending "nan"/"inf" as progress. | Anyone updating several qubes | Replay with the real classes: 8 qubes → 1.28 M progress lines and 31.7 s of GUI CPU; fixed: 816 lines, 0.02 s. | Ready: only changed bars printed; qube progress must be a finite number in 0–100; GUI hardened too. | Sanitization unchanged; the robustness fix removes a way for one qube to abort other qubes' updates (no security impact claimed). |
| 8 | **Small 10-per-second timers in every qube kernel.** `meminfo-writer` reads `/proc/meminfo` every 100 ms; KFENCE re-arms a 100 ms timer; on upstream `main` meminfo-writer also rewrites `memory/swapinfo` every tick when no swap is used. | Every running qube and dom0 | REAL HW: meminfo-writer 10.4 wakeups/s (~50 µs each), KFENCE 9.6/s. LAB: 269 swapinfo writes in 30 s from one idle qube. | swapinfo: ready (main only; 4.3 unaffected). KFENCE `kfence.deferrable=1`: maintainer trade-off (~35 % fewer samples on idle CPUs). meminfo-writer back-off: proposal only — revisit after fix 1. | Qube-side; same xenstore protocol. |
| 9 | **dom0 tray widgets make many redundant management calls; the disk-space widget had two bugs** (new qubes never warned about; any error stopped all future warnings). | dom0, at login and every 2 minutes | LAB: disk-space checks 54 → 17 calls; qui-domains start-up 218 → 93; per-qube state calls after (re)connect 23 → 0. | Ready with tests (5 commits). | Disk usage still read fresh; event-maintained states never overwritten (tested). |
| 10 | **qubesd stalls on 4.3**: listing qubes asks libvirt 7 times per running qube; `qvm-shutdown` of a slow qube can freeze qubesd (fixed on `main` as `bc93a9b`, not in 4.3); LVM usage refreshed after every step (QubesOS/qubes-issues#7224). | Every dom0 tool and widget on 4.3 | LAB + SOURCE; UNIT for the 7 → 3 libvirt-call patch. | 4.3 patch dropped (small gain; `main` already caches the state since QubesOS/qubes-core-admin#819); backport of `bc93a9b` recommended; others proposals. | Same values returned; no policy change. |
| 11 | **sys-whonix burns CPU and disk when Tor cannot connect** (offline laptop, captive portal, blocked Tor): the clock-sync tool re-checks every 3–10 s, each time through 6 privileged helper actions. | sys-whonix while Tor is down | LAB (Tor stuck): ~25 % of 2 vCPUs, ~16 new processes/s, ~14 journal lines/s, ~25 GiB/day of journal writes. A Whonix developer could not reproduce it with newer packages — possibly fixed (QubesOS/qubes-issues#11013). | Whonix-side proposals: quieter PAM logging, tray app reacting only to Tor files being created/removed, one combined check, or Tor's own "connected" event. Simple "retry less often" was rejected (see 4). | Tor, firewall and privilege rules unchanged. |
| 12 | **The journal writes far more than it logs** (large page-cache folios: one byte written through journald's mmap dirtied 126 KiB on real hardware). | Every qube; app qubes and disposables discard the root volume at shutdown anyway | REAL HW: 5.5–11 KiB written per log line. | Proposal only: a volatile journal for qubes whose root is not persistent (QubesOS/qubes-issues#8832) trades RAM for SSD writes. | Logs still exist during the session. |
| 13 | **Smaller items** — audio "underrun" log spam when an app records with no microphone attached (~19 lines/s; rate limit tested 1000 → 1); `qrexec-agent` wakes once per second (fix tested: idle wakeups → 0, child signal state identical to upstream, SIGTERM still honoured within milliseconds under a request flood); Debian printer applet runs in every GUI qube with printing off (18 MB; fix tested); backup sparse scan 2–3.7× faster with byte-identical output; dom0 GUI daemon asks for a notification on every message it sends (fix tested on bare metal: one event-channel interrupt per message to the qube -> 0, [`bare-metal/guid/`](bare-metal/guid/RESULTS.md); submitted as QubesOS/qubes-gui-daemon#197); tray-icon tinting with a lookup table (byte-identical over all colours; dropped: too little benefit for reviewer time); sys-net/sys-usb stubdomains redraw an unwatched screen 33 times/s (patch syntax-checked only). | — | as stated | as stated | as stated |

**Checked, no problem found:** idle and paused audio cost nothing (REAL HW 0.00 wakeups/s); sys-firewall rule updates
and network scripts are event-driven and nothing in the default firewall sends packets to user space; network offloads
are on in qubes; xen-netback, gntdev/gntalloc, evtchn, pciback and xen-balloon do not poll; Xen already uses HWP and
credit2 defaults; qrexec policy evaluation is cached (~1 ms); qubesd does not save `qubes.xml` periodically; window
icons, clipboard, cursor and fullscreen video paths are fine; merging GUI damage rectangles would save < 0.1 % CPU.

## 2. Patches

See [`PATCHES-INDEX.md`](PATCHES-INDEX.md) for every patch, its tests, review verdict and the branches it applies to
(`main` and/or `release4.3`). Patches are under [`patches/`](patches/) and per-area directories. They are authored as
`faycalbaklouti` with `Co-authored-by: sisyphus-dev-ai`. The copies here are unsigned; what went upstream was signed by the author (see
`PATCHES-INDEX.md`, "Upstream status").

## 3. What is still open

1. Real-hardware before/after runs ([`bare-metal/`](bare-metal/README.md)): fixes 1, 2 and 3, the GUI daemon change
   and the fork-server change are done on bare metal, including a rerun of fix 1's raised-maximum case with its
   fix. Not run there: laptops, suspend, PCI qubes and the other patches.
2. blkback: tested on bare metal with dom0 as backend and 80 rings ([`bare-metal/blkback/`](bare-metal/blkback/RESULTS.md)); still open: a real S3 suspend,
   a lockdep/KASAN kernel and a run on mainline or 7.3.x. The series applies to mainline and compiles there at W=1.
   It went to the Linux block and Xen lists on 2026-12-11 as an anonymous RFC without Signed-off-by
   ([thread](https://lore.kernel.org/all/179697602708.1478284.8174483922264450108@proton.me/T/)), for a maintainer to take over. The mail provider held the cover letter back for hours, so it reached the lists late and more than once; it is also in
   [`patches/platform-linux-xen-blkback-series-v3-0of2-cover-letter.txt`](patches/platform-linux-xen-blkback-series-v3-0of2-cover-letter.txt). Roger Pau Monné replied that they can't take a patch without a Signed-off-by, and that he doesn't feel comfortable taking the patches over under his name.
3. Fork-server-early change: tested on bare metal and dropped (no earlier first window on 4.3; `main` not tested).
4. Kernel calibration one-liner: build and boot.
5. The libxenvchan fix of QubesOS/qubes-vmm-xen#224 went to xen-devel on 2026-12-11 as an anonymous RFC without
   `Signed-off-by` ([message](https://lore.kernel.org/all/179697601127.1478221.11641778781224378619@proton.me/)), for a maintainer to take over.
   Upstream PR texts keep the evidence tiers exactly as stated here.

From 2026-12-09 to 2026-12-11 sixteen PRs went upstream with signed commits. The memory-balancing change
(QubesOS/qubes-core-admin#1006) has a bare-metal A/B, including runs with memory made short and with a
maximum raised during a growth ([`bare-metal/qmemman/`](bare-metal/qmemman/RESULTS.md)). After a maintainer review on 2026-12-10 it is
split into a tests-first commit and the change, with shorter texts. Without a fix, the run with the maximum raised
left the qube short; the change now includes the fix. In a rerun on the same server the qube fell below its use
in 1 of 16 repeats with the fix, 2 of 16 with stock and 16 of 16 without the fix
([`bare-metal/qmemman/s3b-rerun/`](bare-metal/qmemman/s3b-rerun/RESULTS.md)).

## 4. Ideas that were rejected or corrected because they would change security or did not hold up

| Idea | Why it was dropped |
|---|---|
| nftables flowtable fast path for forwarded traffic in sys-net | Fast-pathed connections skip firewall rules added while they are open (VPN kill switches, DNS fail-closed); a reviewer reproduced a DNS leak to 8.8.8.8 after switching DNS to fail-closed; the TCP window check is lost. Benefit only ~0.2 % of a core at 25 Mbit/s. |
| Slicing-by-8 checksum for file copy | Lookups indexed by raw data bytes create a cache-timing channel between qubes (model: file type and parts of tiny files recognisable). Slicing-by-4 keeps 82 % of the saving without it. |
| zlib's CRC in the file-copy library | New SIMD code on untrusted data in dom0's and the setuid unpackers. |
| Skipping update checks in qubes whose template is already flagged (or "checked recently") | Any qube can set its template's flag → one qube could switch off checks in sibling qubes (cross-qube channel); a "checked recently" hint from qube reports would let a compromised qube suppress notifications. |
| Parallel backup restore decryption | Its memory guard would rely on unauthenticated values from the backup header. |
| "Retry less often" in sys-whonix's clock sync | Workstations could send traffic with a skewed clock for up to ~1 minute after Tor connects. |
| "Wait before shrinking a qube" / larger threshold in memory balancing | Starves growing qubes, stalls qube starts; the larger threshold barely helps and makes the free-memory figure used by preloaded disposables stale. |
| qui-devices skipping halted qubes | A microphone can stay attached to a halted qube in qubesd's state; skipping would hide it (and widens QubesOS/qubes-issues#11303). |
| Closing the domain-stats stream while the menu is hidden | CPU shows 0 % for 3 s after each reopen; negligible saving. |
| Starting the fork server with `&` (first prototype) | Made every qrexec service ignore Ctrl+C (SIGINT/SIGQUIT), reproduced live. |
| Infinite poll timeouts in the GUI agent/daemon | Crash/destroy of a qube is only detected by the 1 s wakeup. |
| dom0 audio daemon on libpulse's own main loop (as written) | Hangs after an audio-server reconnect (leaked duplicate events), shown with a test harness. |
| PipeWire minimum quantum in qubes (as written) | Only half of PipeWire's own VM rule; +32 ms round trip for calls; no browser test. |
| zstd as default backup compression | Older Qubes releases and rescue media cannot restore it by default — a maintainer decision. |
| Proactive compaction off in dom0 | Real dom0s need high-order pages (GPU/TTM); saving is 2 wakeups/s. |
| meminfo-writer adaptive back-off (as written) | Slower reaction to sudden memory bursts; only ~half the saving on real hardware while memory balancing churns. |
| Earlier qrexec "one write / one read" change (QubesOS/qubes-core-qrexec#258) | Helped in the nested lab but not on real hardware — the reason this review never claims a speed-up from the lab alone. |

## 5. Side findings that are not about performance (no security impact demonstrated)

These came up during the review. None was demonstrated end to end on a live system; each is published only as the
verifiable fact with the exact check, and none was reported to the Qubes security team.

| Finding | Verifiable fact | Check |
|---|---|---|
| qubes-firewall compares port ranges as strings when deciding which existing connections to cut after a rule change (`qubesagent/firewall.py:249-253`, used at `:638-642`) | With a rule "accept tcp 100-200", connections to ports 1000 and 1500 are treated as allowed (`"100" <= "1500" <= "200"`), so they may survive the clean-up; new connections are still filtered by nftables with numeric ranges. | `notes/side-finding-firewall-is_blocked.md` (calls the real upstream method). Fix: compare integers. |
| qmemman accepts arbitrarily long digit strings in a qube's `memory/meminfo` | In a model on the real modules, a ~400-digit value makes every `do_balance()` raise `OverflowError`, so balancing stops until that qube writes a normal value. | Unit test in the qmemman series (commit 5) fails on upstream with `OverflowError`; not tried on a live system. |
| xen-blkback halts a ring with a bogus index in a non-freezable wait | LAB, throwaway qube as backend: with the stock 6.18.64 module `pm_test=freezer` failed after 20 s ("1 tasks refusing to freeze", EBUSY); with the one-line fix it succeeded and the ring stayed halted after the thaw. REAL HW, dom0 as backend (bare metal): the same failure with the stock module, and the freeze completed with the fix ([`bare-metal/blkback/`](bare-metal/blkback/RESULTS.md)). Not tested: a real S3 suspend. | `notes/platform.md` §1.9, `notes/verify-platform-fable-r2.md`; fix = patch 1/2 of `patches/platform-linux-xen-blkback-series-v3-*`. |

## 6. Lab incident (transparency)

At 05:15 UTC on 2026-12-08 a mutation-test loop run by one of this review's own verifiers drove the AWS host out of
memory; the kernel killed the shared Qubes lab VM. The lab was rebooted with the documented script; dom0 recovered
without storage errors, but its graphical session was not logged in again. Lab measurements running at that moment
were discarded. Details: `notes/INCIDENT-lab-vm-oom-killed-20261208-0515.md`. Lesson: memory-unbounded test runs on a
shared host need a memory cap.

## 7. Repository layout

| Path | Contents |
|---|---|
| `PATCHES-INDEX.md` | Every patch, its tests, reviews and target branches. |
| `notes/` | One report per area (`netvm`, `vm-idle`, `gui`, `audio`, `dom0-mgmt`, `dom0-desktop`, `vm-lifecycle`, `qrexec-io`, `platform`, `maintenance`), implementation reports (`impl-*`), the qmemman fix report, and every adversarial verification (`verify-*.md`). |
| `patches/` | Exported patches (`git am`-able), incl. `release4.3/` variants. |
| `<area>/`, `verify-*/`, `bench/` | Scripts, harnesses, models and raw evidence per area (upstream clones, virtualenvs and build products removed). |
| `coordination/` | The shared brief, implementation brief, verification template, coordination log and the coordinator's measurement scripts. |

Upstream code reviewed: current default branches fetched 2026-12-08 (`notes/upstream-commits.txt`). Written with AI
assistance; all numbers carry their evidence tier.
