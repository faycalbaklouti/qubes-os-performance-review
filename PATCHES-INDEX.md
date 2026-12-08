# Patch index — broad Qubes OS performance review (2026-12-08)

All patches live on the AWS host under `/srv/qubes-lab/runs/perf-broad-20261208/` (paths below are relative to it).
Nothing was pushed or submitted anywhere. Commits are authored as faycalbaklouti with the trailer
`Co-authored-by: sisyphus-dev-ai`; none is GPG-signed (the submitter must sign, which changes the hashes).
"Verified" = reviewed by both Fable 5.2 and Gemini 4 Carbon (direct providers) after the last code change.

## Ready for a (draft) upstream PR

| Repo | Patch(es) | What | Tests (pre-fix → post-fix) | Reviews | Applies to |
|---|---|---|---|---|---|
| qubes-core-admin | `patches/qubes-core-admin/qmemman-churn/series-main/0001..0005` (`series-release4.3/` for 4.3) | 1 memory balancing: no surplus re-balance on every meminfo update (5 s leading-edge limit, urgent bypasses, growth bypass clamped), 2 skip unchanged targets, 3 read static-max only when needed, 4 request socket without 0.5 s poll, 5 reject absurd meminfo values (robustness of existing code) | 25 fail → 37 pass, then 1 → 39/40/41/42 (both branches) | Fable + Gemini, 3 rounds; final: ship as draft PR (wording fixes listed in notes/verify-qmemman-fix-fable-r3.md) | main, release4.3 |
| qubes-linux-utils | `patches/qubes-linux-utils/filecopy-crc-PRIMARY-slice4-000{1,2}` | file copy: slicing-by-4 CRC-32 (identical values) + 64 KiB chunks | new chunk test fails on upstream; 296,337 equality cases, 7 mutants caught; live lab interop both directions | Fable + Gemini (slice-8 rejected: cache side channel) | main, release4.3 |
| qubes-linux-utils | `patches/qubes-linux-utils/vm-idle-0001-meminfo-writer-do-not-rewrite-swapinfo...` | meminfo-writer: stop rewriting `memory/swapinfo` every 100 ms when no swap is used | 4/5 scenarios fail → pass; lab 269 → 1 writes/30 s | Fable: ship; Gemini: pending at writing time | main only (4.3 unaffected) |
| qubes-core-agent-linux | `patches/qubes-core-agent-linux/0001-mount-dirs-do-not-reload-systemd-configuration.patch` (+`release4.3/`) | drop obsolete `systemctl daemon-reload` at every qube boot | 4 fail → 7 pass; lab A/B identical unit states | Fable + Gemini: confirmed | main, release4.3 |
| qubes-core-agent-linux | `patches/qubes-core-agent-linux/vm-idle-0001-Start-the-printer-applet-only-if-the-cups-service-is.patch` | Debian: printer applet only when cups service enabled | packaging + autostart-decision test; lab Debian 13 boots | Fable: ship; Gemini: pending at writing time | main, release4.3 |
| qubes-desktop-linux-common | `patches/qubes-desktop-linux-common/000{1,2}` (+`release4.3/`) | skip app-menu runs for auto-cleanup disposables (3→0 / 5→0 runs) | 3 fail → pass; 2 fail → pass; name-reuse race test | Fable + Gemini: confirmed (not run in a live qubesd) | main, release4.3 |
| qubes-core-admin-client | `patches/qubes-core-admin-client/0001-qvm-template-don-t-gzip...` | template install without gzip round trip (`rpm2archive -n`, plain tar; Requires rpm ≥ 4.17) | 7 fail → 145 OK | design verified by both; implementation not separately re-reviewed | main, release4.3 |
| qubes-core-admin | `patches/qubes-core-admin/0001-tarwriter-check-a-whole-zero-buffer...` | backup sparse scan fast path (byte-identical output) | 3200 != 800 → 21 OK | design verified by both | main (4.3: test anchor differs) |
| qubes-core-admin-linux | `patches/qubes-core-admin-linux/000{1,2}` | vmupdate: finite progress values only (robustness) + print only changed bars (O(N²) → O(N)) | 3 fail → 48; 14436 ≤ 1212 → 49 | design verified by both | main |
| qubes-desktop-linux-manager | `patches/qubes-desktop-linux-manager/0001-qui-updater-ignore-progress-values...` | updater GUI: ignore non-finite progress (robustness) | OverflowError → 89 passed | design verified by both | main |
| qubes-desktop-linux-manager | `patches/qubes-desktop-linux-manager/dom0-desktop-000{1..4}` | disk-space widget: check new qubes, survive errors, one reply per pool; qui-domains lazy disk usage | each new test fails before, passes after | design verified by both | main (3 cherry-pick to 4.3) |
| qubes-core-admin-client | `patches/qubes-core-admin-client/dom0-desktop-0001-app-take-power-states...` | fill empty power-state caches from `admin.vm.List` (never overwrite) | 013 fails → pass; 014 guards no-overwrite | design verified by both | main (4.3 needs port + 6543311) |
| qubes-core-admin (4.3 only) | `dom0-mgmt/patches/qubes-core-admin-release4.3/0001-vm-query-libvirt-domain-state-once...` | `get_power_state()` 7 → 3 libvirt calls per running qube | 5/7 fail → 7/7 | Fable + Gemini: confirmed | release4.3 |

## Promising but NOT ready (more testing required)

| Repo | Patch | Status / what is missing |
|---|---|---|
| Linux (dom0) | `patches/platform-linux-xen-blkback-idle-wakeups-v3.patch` | idle blkback rings wake 0×/s instead of 10×/s; W=1 -Werror clean; lab two-qube tests pass (v2: hostile frontend, resize, freezer; v3: I/O, purge timing, idle). Needs: dom0 as backend, real S3, 70–80 rings, KASAN/lockdep stress, real-hardware numbers, Signed-off-by. v3 delta review in progress at writing time. |
| Linux (dom0) | `patches/platform-linux-xen-blkback-halted-ring-freezable.patch` | separate fix for a pre-existing freezer blocker; built, not run. |
| qubes-gui-agent-linux | `patches/qubes-gui-agent-linux/0001-Start-qrexec-fork-server-before-processing-autostart.patch` | first app ~0.5 s sooner, but changes what `qubes.WaitForSession` means → may move autostart work into the first use of preloaded disposables; measure on real hardware first. |
| qubes-linux-kernel / qubes-vmm-xen-stubdom-linux | `patches/qubes-linux-kernel/0001-Skip-PIT-based...`, `patches/qubes-vmm-xen-stubdom-linux/...`, `patches/linux/v*/` | removes ~67 ms PIT calibration per PVH boot (+ stubdomain); applies (dry run) to 7.3.7 / 6.18.62 / 6.6.44; never built or booted. |
| qubes-core-qrexec | `patches/qubes-core-qrexec/vm-idle-0001-agent-do-not-wake-up-every-second-when-idle.patch` (+release4.3) | idle wakeup removed, child signal state identical to upstream; Fable: SIGTERM can be postponed under a saturated loop → needs the 9-line `sigpending()` follow-up. |
| qubes-gui-agent-linux / qubes-gui-daemon | GUI commits (impl in progress at writing time; prototypes in `gui/patches/`) | backing-pixmap-only grants (lab −42 % Xorg CPU), non-blocking vchan flush, tray tint LUT (identical output). |
| qubes-gui-agent-linux | `audio/patches/qubes-gui-agent-linux/0001-pipewire-rate-limit...` | xrun log rate limit; tested 1000 → 1; add expiry test + reset on stream pause. |
| qubes-gui-agent-xen-hvm-stubdom | `patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh{,-release4.3}.patch` | 3 s VGA refresh without a viewer; syntax-compiled only; needs a stubdomain build + live viewer test. |

## Rejected (kept only for the record)

`patches/qubes-linux-utils/filecopy-crc-REJECTED-slice8-*` (cache side channel), `audio/patches/qubes-gui-daemon/0001-pacat...pa_mainloop` (hangs after reconnect as written), `audio/patches/qubes-gui-agent-linux/0002-...min-quantum` (incomplete; WebRTC risk), the meminfo-writer back-off prototypes (`patches/vm-idle-qubes-linux-utils-*-meminfo-writer-backoff.patch`), blkback v1/v2 (superseded by v3), `dom0-mgmt/patches/qubes-core-admin-main/*` (superseded by the qmemman series), `patches/vm-idle-qubes-core-qrexec-agent-idle-timeout.patch` and `patches/vm-idle-qubes-linux-utils-main-0001-swapinfo-every-tick.patch` (flattened prototypes, superseded).
