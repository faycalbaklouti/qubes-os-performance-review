# Patch index — broad Qubes OS performance review (2026-12-08)

All patches live on the AWS host under `/srv/qubes-lab/runs/perf-broad-20261208/` (paths below are relative to it).
Commits are authored as faycalbaklouti with the trailer `Co-authored-by: sisyphus-dev-ai`. The copies here are
unsigned; what went upstream was signed by the author, which changed the hashes (see "Upstream status" below).
"Verified" = reviewed by both Fable 5.2 and Gemini 4 Carbon (direct providers) after the last code change.

## Upstream status (2026-12-09)

Checked on 2026-12-09 against the current upstream default branches: every patch below was applied with
`git apply --check` in fresh clones, upstream commits on the touched files since 2026-12-06 were listed, and
open and closed PRs plus `qubes-issues` were searched for the same topic. None of them is already fixed upstream. Submissions are paced on purpose:
Qubes OS asks contributors to disclose AI use (every text below does) and warns that AI-assisted
contributors can overwhelm its few human reviewers, and this account already had 25 open items upstream.

### Submitted

| Repo | Change | Upstream | Evidence stated in the PR |
|---|---|---|---|
| qubes-core-admin | qmemman: no surplus re-balance on every meminfo update (series commit 1) | draft [QubesOS/qubes-core-admin#1006](https://github.com/QubesOS/qubes-core-admin/pull/1006); diagnosis comment on QubesOS/qubes-issues#11121: [comment](https://github.com/QubesOS/qubes-issues/issues/11121#issuecomment-7546007858) | unit tests (25 fail on main, 37 pass); model replay of the #11121 debug log (337 -> 17 balances); not run on real hardware (draft). The comment shows that log's paused disposables get no target change: the churn is between six running qubes |
| qubes-desktop-linux-manager | disk-space widget: check qubes created later; keep checking after a failed refresh | [QubesOS/qubes-desktop-linux-manager#362](https://github.com/QubesOS/qubes-desktop-linux-manager/pull/362) | unit tests (each new test fails without its commit; the new-qube test only with a constructor `TypeError` on main) + `./run-tests.sh`; not run in a real Qubes session |
| qubes-linux-utils | meminfo-writer: stop rewriting `memory/swapinfo` on every sample (main only) | [QubesOS/qubes-linux-utils#155](https://github.com/QubesOS/qubes-linux-utils/pull/155) | unit harness (not in the PR) + nested-lab write counts with the raw output linked; not real hardware |

Earlier PRs from the same review line, still open: QubesOS/qubes-core-qrexec#258 (draft; maintainers ran the
openQA qrexec perf test; the nested-lab gain did not show on real hardware), QubesOS/qubes-core-qrexec#257,
QubesOS/qubes-core-agent-linux#706, QubesOS/qubes-vmm-xen#224 (its only red CI job is the Arch VM build, which
fails because Arch renamed `iasl` to `acpica`; QubesOS/qubes-vmm-xen#225 fixes that, unrelated to the patch).

### Queued, most useful first, with the reason each one waits

| # | Repo | Patch | Applies to current upstream | Duplicates / related | Why it waits |
|---|---|---|---|---|---|
| 1 | qubes-core-admin | qmemman series commits 2-4 (unchanged targets, static-max read, no 0.5 s poll) | yes (main) | follow-ups of the draft above | after maintainers react to commit 1 |
| 2 | qubes-core-agent-linux | mount-dirs: no `systemctl daemon-reload` at every boot | yes (main, release4.3) | none found | this account already has 4 open PRs in this repo |
| 3 | qubes-core-qrexec | qrexec-agent: no wakeup every second when idle | yes (main) | none found | #257 and #258 from this account still await review |
| 4 | qubes-core-admin | tarwriter: check a whole zero buffer at once (backup) | yes (main) | none found | pacing (several open items in core-admin) |
| 5 | qubes-core-admin-client | qvm-template: no gzip round trip | yes (main) | related: #201 (rpm2archive, merged 2021), qubes-issues#8876 (closed) | pacing |
| 6 | qubes-desktop-linux-common | no app-menu runs for auto-cleanup disposables | yes (main) | none found | unit tests only; needs one run in a real qubesd first |
| 7 | qubes-core-agent-linux | Debian: printer applet only with the cups service | yes (main) | none found | same repository load as #2 |
| 8 | qubes-desktop-linux-manager | disk-space widget: one usage reply per pool; qui-domains: lazy disk usage | yes (main) | none found | performance follow-ups of the bug-fix PR |
| 9 | qubes-core-admin-client | take power states from admin.vm.List when none is cached | yes (main) | none found | pacing |
| 10 | qubes-linux-utils | file copy: slicing-by-4 CRC-32 + 64 KiB chunks | yes (main) | none found | security-sensitive path (table lookups on data from qubes in dom0 and the unpackers): ask maintainers about the cache-timing trade-off first |
| 11 | qubes-gui-agent-linux | dummyqbs: grant-share only window backing pixmaps | yes (main) | related: qubes-issues#3175 | needs a real GUI session and the openQA GUI tests |
| 12 | qubes-core-admin-linux, qubes-desktop-linux-manager | vmupdate: finite progress only + print only changed bars; qui-updater: ignore non-finite progress | yes (main) | open #212 and #213 change the same vmupdate files | wait until #212/#213 land |
| 13 | qubes-core-admin (release4.3) | `get_power_state()`: 7 -> 3 libvirt calls | yes (release4.3) | main already has #819 (libvirt state cache) | ask whether a 4.3 backport of #819 is preferred |
| 14 | qubes-gui-daemon | ask for vchan read events only when the ring is full | yes (main) | none found | model + compile only; never run in a real `qubes-guid` |
| - | qubes-core-admin | qmemman series commit 5 (reject absurd meminfo values) | yes (main) | none found | its own small robustness PR later |
| - | qubes-gui-daemon | tray-icon tint lookup table | conflicts in `.gitignore` only | none found | dropped: too little benefit for reviewer time |

## Ready for a (draft) upstream PR

| Repo | Patch(es) | What | Tests (pre-fix → post-fix) | Reviews | Applies to |
|---|---|---|---|---|---|
| qubes-core-admin | `patches/qubes-core-admin/qmemman-churn/series-main/0001..0005` (`series-release4.3/` for 4.3; tags `qmemman-series-r4`) | 1 memory balancing: no surplus re-balance on every meminfo update (5 s leading-edge limit, urgent bypasses, growth bypass clamped), 2 skip unchanged targets, 3 read static-max only when needed, 4 request socket without 0.5 s poll, 5 reject absurd meminfo values (robustness of existing code) | 25 fail → 37 pass, then 1 → 39/40/41/42 (both branches); a test guard makes the mutant that caused the lab OOM fail in seconds | Fable + Gemini, 3 review rounds → ship as draft PR; round 4 applied their wording corrections only | main, release4.3 |
| qubes-linux-utils | `patches/qubes-linux-utils/filecopy-crc-PRIMARY-slice4-000{1,2}` | file copy: slicing-by-4 CRC-32 (identical values) + 64 KiB chunks | new chunk test fails on upstream; 296,337 equality cases, 7 mutants caught; live lab interop both directions | Fable + Gemini (slice-8 rejected: cache side channel) | main, release4.3 |
| qubes-linux-utils | `patches/qubes-linux-utils/vm-idle-0001-meminfo-writer-do-not-rewrite-swapinfo...` | meminfo-writer: stop rewriting `memory/swapinfo` every 100 ms when no swap is used | 4/5 scenarios fail → pass; lab 269 → 1 writes/30 s | Fable + Gemini: ship | main only (4.3 unaffected) |
| qubes-core-agent-linux | `patches/qubes-core-agent-linux/0001-mount-dirs-do-not-reload-systemd-configuration.patch` (+`release4.3/`) | drop obsolete `systemctl daemon-reload` at every qube boot | 4 fail → 7 pass; lab A/B identical unit states | Fable + Gemini: confirmed | main, release4.3 |
| qubes-core-agent-linux | `patches/qubes-core-agent-linux/vm-idle-0001-Start-the-printer-applet-only-if-the-cups-service-is.patch` | Debian: printer applet only when cups service enabled | packaging + autostart-decision test; lab Debian 13 boots | Fable + Gemini: ship (saving applies to Debian-based qubes) | main, release4.3 |
| qubes-desktop-linux-common | `patches/qubes-desktop-linux-common/000{1,2}` (+`release4.3/`) | skip app-menu runs for auto-cleanup disposables (3→0 / 5→0 runs) | 3 fail → pass; 2 fail → pass; name-reuse race test | Fable + Gemini: confirmed (not run in a live qubesd) | main, release4.3 |
| qubes-core-admin-client | `patches/qubes-core-admin-client/0001-qvm-template-don-t-gzip...` | template install without gzip round trip (`rpm2archive -n`, plain tar; Requires rpm ≥ 4.17) | 7 fail → 145 OK | Fable + Gemini (design and final commit): ship as draft PR | main, release4.3 |
| qubes-core-admin | `patches/qubes-core-admin/0001-tarwriter-check-a-whole-zero-buffer...` | backup sparse scan fast path (byte-identical output) | 3200 != 800 → 15/21 OK | Fable + Gemini: ship as draft PR | main (4.3: test anchor differs) |
| qubes-core-admin-linux | `patches/qubes-core-admin-linux/000{1,2}` | vmupdate: finite progress values only (robustness; values > 100 end parsing at 100 %) + print only changed bars (O(N²) → O(N)); merge together, in order | 3 fail → 48; 14436 ≤ 1212 → 49 | Fable + Gemini: ship as draft PR | main |
| qubes-desktop-linux-manager | `patches/qubes-desktop-linux-manager/0001-qui-updater-ignore-progress-values...` | updater GUI: ignore non-finite progress (robustness) | OverflowError → 92 passed (rebased on upstream 969aa38) | Fable + Gemini: ship as draft PR | main |
| qubes-desktop-linux-manager | `patches/qubes-desktop-linux-manager/dom0-desktop-000{1..4}` | disk-space widget: check new qubes, survive errors, one reply per pool; qui-domains lazy disk usage (survives qubesd restarts) | each new test fails before, passes after; qui 137 → 142 (rebased on upstream 969aa38) | Fable + Gemini: ship as draft PR | main (3 cherry-pick to 4.3; 4th with a context conflict) |
| qubes-core-admin-client | `patches/qubes-core-admin-client/dom0-desktop-0001-app-take-power-states...` | fill empty power-state caches from `admin.vm.List` (never overwrite) | 013 fails → pass; 014 guards no-overwrite | Fable + Gemini: ship as draft PR | main (4.3 needs port + 6543311) |
| qubes-core-qrexec | `patches/qubes-core-qrexec/vm-idle-0001-agent-do-not-wake-up-every-second-when-idle.patch` (+`vm-idle-release4.3-0001-...`; commits 8b65d12 / 7e12797) | qrexec-agent: no idle wakeup (5 context switches in 5 s → 0); SIGTERM still honoured within ms under a request flood (`sigpending()` check) | idle test fails on upstream; flood test fails on the previous version 35/36, passes on this one in every run; child signal state 39/39 identical to upstream (user, root/PAM, fork-server) | Fable (suggested the flood fix) + Gemini (final commit): ship | main, release4.3 |
| qubes-core-admin (4.3 only) | `dom0-mgmt/patches/qubes-core-admin-release4.3/0001-vm-query-libvirt-domain-state-once...` | `get_power_state()` 7 → 3 libvirt calls per running qube | 5/7 fail → 7/7 | Fable + Gemini: confirmed | release4.3 |
| qubes-gui-agent-linux | `patches/qubes-gui-agent-linux/gui-0001-dummyqbs-grant-share-only-window-backing-pixmaps.patch` (+`release4.3/`) | qube X driver: grant-share only window backing pixmaps (LAB A/B: Xorg CPU −41 %, kernel −88 %, grant churn → 0) | 15 failed checks → 0 (real driver source against stubs) | Fable + Gemini: draft PR; needs a real GUI session + openQA GUI tests before leaving draft | main, release4.3 |
| qubes-gui-daemon | `patches/qubes-gui-daemon/gui-0001-gui-common-ask-for-vchan-read-events-only-when-the-r.patch` (+`release4.3/`) | dom0 GUI daemon: non-blocking flush, read notifications only when the ring is full (Xen backend only) | model test: 1000 notifications/1000 messages → 0; both EOF cases restart instead of exiting | Fable + Gemini: draft PR; model + compile only, never run in a real `qubes-guid` | main, release4.3 |
| qubes-gui-daemon | `patches/qubes-gui-daemon/gui-0002-trayicon-tint-only-the-updated-area-using-a-lookup-t.patch` (+`release4.3/`) | tray-icon tint lookup table + upload only the updated area (byte-identical output) | 3,539,072 extra uploaded pixels → 0; 302 M pixels identical | Fable + Gemini: draft PR (low value) | main, release4.3 |

## Promising but NOT ready (more testing required)

| Repo | Patch | Status / what is missing |
|---|---|---|
| Linux (dom0) | series `patches/platform-linux-xen-blkback-series-v3-1of2-halted-ring-freezable.patch` + `...-2of2-idle-wakeups.patch` (tag `blkback-series-v3`) | 2/2: idle blkback rings wake 0×/s instead of 10×/s (W=1 -Werror clean; lab two-qube tests pass — v2: hostile frontend, resize, freezer; v3: I/O, grant release within 100 ms of expiry as stock, idle). 1/2: a ring halted by a bogus request index no longer blocks the freezer (lab, qube as backend: stock `pm_test=freezer` EBUSY after 20 s; patched rc=0, ring stays halted). Both reviewers: ready for an RFC to xen-devel. Before real dom0s: dom0 as backend, real S3, 70–80 rings, KASAN/lockdep stress, repeat round-2 tests on v3, real-hardware numbers, Signed-off-by. |
| qubes-gui-agent-linux | `patches/qubes-gui-agent-linux/0001-Start-qrexec-fork-server-before-processing-autostart.patch` | first app ~0.5 s sooner, but changes what `qubes.WaitForSession` means → may move autostart work into the first use of preloaded disposables; measure on real hardware first. |
| qubes-linux-kernel / qubes-vmm-xen-stubdom-linux | `patches/qubes-linux-kernel/0001-Skip-PIT-based...`, `patches/qubes-vmm-xen-stubdom-linux/...`, `patches/linux/v*/` | removes ~67 ms PIT calibration per PVH boot (+ stubdomain); applies (dry run) to 7.3.7 / 6.18.62 / 6.6.44; never built or booted. |

| qubes-gui-agent-linux | `audio/patches/qubes-gui-agent-linux/0001-pipewire-rate-limit...` | xrun log rate limit; tested 1000 → 1; add expiry test + reset on stream pause. |
| qubes-gui-agent-xen-hvm-stubdom | `patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh{,-release4.3}.patch` | 3 s VGA refresh without a viewer; syntax-compiled only; needs a stubdomain build + live viewer test. |

## Rejected (kept only for the record)

`patches/qubes-linux-utils/filecopy-crc-REJECTED-slice8-*` (cache side channel), `audio/patches/qubes-gui-daemon/0001-pacat...pa_mainloop` (hangs after reconnect as written), `audio/patches/qubes-gui-agent-linux/0002-...min-quantum` (incomplete; WebRTC risk), the meminfo-writer back-off prototypes (`patches/vm-idle-qubes-linux-utils-*-meminfo-writer-backoff.patch`), blkback v1/v2 (superseded by v3), `dom0-mgmt/patches/qubes-core-admin-main/*` (superseded by the qmemman series), `patches/vm-idle-qubes-core-qrexec-agent-idle-timeout.patch` and `patches/vm-idle-qubes-linux-utils-main-0001-swapinfo-every-tick.patch` (flattened prototypes, superseded).
