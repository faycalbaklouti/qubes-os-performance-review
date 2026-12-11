# Patch index — broad Qubes OS performance review (2026-12-08)

All patches are in this repository, under `patches/` and the per-area directories (paths below are relative to its root).
Commits are authored as faycalbaklouti with the trailer `Co-authored-by: sisyphus-dev-ai`. The copies here are
unsigned; what went upstream was signed by the author, which changed the hashes (see "Upstream status" below).
"Verified" = reviewed by two independent adversarial reviewers after the last code change.

## Upstream status

Checked against the current upstream default branches before each submission (2026-12-09 and 2026-12-10): every
patch below was applied with `git apply --check` in fresh clones, upstream commits on the touched files were listed,
and open and closed PRs plus `qubes-issues` were searched for the same topic. None of them is already fixed upstream.
Qubes OS asks contributors to disclose AI use (every text below does) and warns that AI-assisted contributors can
overwhelm its few human reviewers. On 2026-12-09 a maintainer put #363 below in the "low priority" review order
because of the volume of PRs (fixes for mostly theoretical issues go there); since 2026-12-10 five PRs of this line
carry a "Low priority" label. Seven finished changes were held back that day and opened on 2026-12-10 at the user's
request.

### Submitted

| Repo | Change | Upstream | Evidence stated in the PR |
|---|---|---|---|
| qubes-core-admin | qmemman: no surplus re-balance on every meminfo update (series commit 1) | [QubesOS/qubes-core-admin#1006](https://github.com/QubesOS/qubes-core-admin/pull/1006) (opened as a draft, ready for review since 2026-12-09; after a maintainer review on 2026-12-10 it is split into a tests-first commit and the change, with shorter texts; since 2026-12-11 the change includes the fix for the raised-maximum case); diagnosis comment on QubesOS/qubes-issues#11121: [comment](https://github.com/QubesOS/qubes-issues/issues/11121#issuecomment-7546007858) | unit tests (the first commit's 15 pass on main; the change's 31 new tests fail on main, and all 46 pass with it); model replay of the #11121 debug log (337 -> 17 balances); live A/B in the nested Qubes 4.3 lab (real Xen, not bare metal; dom0 and template on current + security-testing packages), stock -> PR -> stock, 180 s each: balances 406 -> 35 -> 359, `memory/target` writes 1956 -> 161 -> 1706; bare-metal A/B on one rented server (Qubes 4.3.2, 32 GiB with memory to spare), stock -> PR -> stock twice, 240 s each: balances 1203-1283 against 49, `memory/target` writes 13,225-14,108 against 539, no swap-out with the PR, a qube growing by 3 GiB never swapped (stock: 4.9 GiB in 5 of 6 tries); with memory short no difference between the versions; with a running qube's maximum raised as it starts growing fast, the PR without the fix wrote the new target late (0.79-0.90 s after the raise; stock: median 0.51 s); in a rerun with the qube's swap emptied before every repeat (16 repeats per version), without the fix the target came 0.8-0.9 s after the raise and the qube fell below its reported use in 16 of 16 repeats (by 106-307 MiB), with the fix 0.5-0.7 s and 1 of 16 (by 58 MiB), stock 0.3-0.8 s and 2 of 16 (by 29 and 56 MiB); the host ran an earlier form of the fix that makes the same decision in every recorded state ([results](bare-metal/qmemman/RESULTS.md), [maximum raised](bare-metal/qmemman/s3b/RESULTS-3b.md), [rerun](bare-metal/qmemman/s3b-rerun/RESULTS.md)). The comment shows that log's paused disposables get no target change: the churn is between six running qubes |
| qubes-desktop-linux-manager | disk-space widget: check qubes created later; keep checking after a failed refresh | [QubesOS/qubes-desktop-linux-manager#362](https://github.com/QubesOS/qubes-desktop-linux-manager/pull/362) | unit tests (each new test fails without its commit; the new-qube test only with a constructor `TypeError` on main) + `./run-tests.sh`; not run in a real Qubes session |
| qubes-linux-utils | meminfo-writer: stop rewriting `memory/swapinfo` on every sample (main only) | [QubesOS/qubes-linux-utils#155](https://github.com/QubesOS/qubes-linux-utils/pull/155) | unit harness (not in the PR) + nested-lab write counts with the raw output linked; not real hardware |
| qubes-core-agent-linux | Debian: start the printer applet only if the `cups` service is enabled | [QubesOS/qubes-core-agent-linux#707](https://github.com/QubesOS/qubes-core-agent-linux/pull/707) | unit test (on main the applet's autostart entry starts without the cups service; with the PR it is skipped); saving measured in a Debian 13 container, not a qube: one process, RSS 35.9 MiB median of 5 runs |
| qubes-linux-utils | qrexec-lib: slicing-by-4 CRC-32 and 64 KiB file-copy chunks | [QubesOS/qubes-linux-utils#156](https://github.com/QubesOS/qubes-linux-utils/pull/156) | new `filecopy-test` (its chunk-count check fails on main), clean with ASan+UBSan; measured in a cloud VM, not a qube: CRC-32 CPU time per GiB 2.26 -> 0.94 s, read()+write() calls for a 64 MiB file 32778 -> 2058 (sender). The checksum stays not constant-time (QubesOS/qubes-issues#7546); slicing-by-8 was left out because half of its lookups are indexed by plain data bytes |
| qubes-desktop-linux-manager | qui-updater: ignore progress values that are not finite | [QubesOS/qubes-desktop-linux-manager#363](https://github.com/QubesOS/qubes-desktop-linux-manager/pull/363) | unit test (`OverflowError` on main) + the update page run against a fake `qubes-vm-update`; not run in a real Qubes session. Maintainer: "low priority" review order |
| qubes-desktop-linux-manager | qui-domains: read disk usage on the first tooltip query | [QubesOS/qubes-desktop-linux-manager#364](https://github.com/QubesOS/qubes-desktop-linux-manager/pull/364) | 3 unit tests (all fail on main); Admin API calls with the mock app: widget start with 35 qubes 323 -> 18 volume calls, tooltip text byte-identical; not run in a real Qubes session |
| qubes-core-admin | tarwriter: check a whole zero buffer at once (backup sparse scan) | [QubesOS/qubes-core-admin#1007](https://github.com/QubesOS/qubes-core-admin/pull/1007) | unit test fails on main (3200 blocks checked, not 800); byte-identical archives (335 sparse files, a 20 GiB template image); `qvm-backup` and `qvm-backup-restore --verify-only` pass with the patched module in the nested Qubes 4.3.2 lab; scan CPU time on a cloud VM outside Qubes, medians of 7 interleaved runs at two host loads: 10.9 -> 6.9 s and 8.9 -> 5.4 s (image), 10.7 -> 4.8 s and 8.5 -> 3.9 s (empty volume) |
| qubes-core-agent-linux | mount-dirs: no `systemctl daemon-reload` at every qube boot (also 4.3: cherry-picks cleanly) | [QubesOS/qubes-core-agent-linux#709](https://github.com/QubesOS/qubes-core-agent-linux/pull/709) | unit tests (2 of 3 fail on main: the stub `systemctl` gets `daemon-reload`); live boots in the nested Qubes 4.3 lab with Debian 13 and Fedora 44 test qubes: no reload from `qubes-mount-dirs.service`, the same unit states apart from `dev-disk-by*` units, custom-persist unchanged; the text says that unit files a template links into `/rw` need their own reload again, as on 4.2 |
| qubes-core-admin-linux | vmupdate: take only 0-100 as progress (`nan`, `inf`, `-3`, `250` and a line of spaces from a qube are text, not progress), and print only the bar that changed (2 commits; GUI-side companion: #363 above) | [QubesOS/qubes-core-admin-linux#250](https://github.com/QubesOS/qubes-core-admin-linux/pull/250) | 5 new unit-test cases fail on main, suite 45 -> 50; the updater GUI's reader fed by the real bars on a cloud VM outside Qubes (5 runs): 8 qubes x 1000 values read as 128064 lines and 216 MiB peak RSS on main, 96 lines and 49.5 MiB with the change; related to QubesOS/qubes-issues#10473, not a fix; not seen in a real update |
| qubes-desktop-linux-common | app menus: skip menu updates for auto-cleanup disposables (removal unchanged; a second commit that also skipped the removal was dropped because it left synced menu files of a removed disposable in dom0) | [QubesOS/qubes-desktop-linux-common#83](https://github.com/QubesOS/qubes-desktop-linux-common/pull/83) | 2 new tests: on main 4 subtests fail; app-menu calls per disposable 3 -> 1, per preloaded disposable 5 -> 2 (core-admin's DispVM code, storage mocked); live in the nested Qubes 4.3 lab: a disposable logged 2 updates and 1 removal before, only the removal with the change; a named disposable 3 calls both times |
| qubes-core-qrexec | qrexec-agent: no wakeup every second when idle (SIGTERM still ends it at once) | [QubesOS/qubes-core-qrexec#259](https://github.com/QubesOS/qubes-core-qrexec/pull/259) | unit test fails on main (2 or 3 wakeups in 3 s of idling); on a cloud VM outside Qubes, socket-vchan build: 59-61 main-thread context switches per minute on main, 0 with the change; live on real Xen (nested Qubes 4.3 lab, the change on qrexec 4.3.15 in a Fedora 44 qube): 0 context switches per 60 s idle (stock 60-64), qrexec calls end as with the stock agent, SIGTERM stops it |
| qubes-core-admin-client | qvm-template: extract the template payload without a gzip round trip (`rpm2archive -n`; requires rpm 4.17) | [QubesOS/qubes-core-admin-client#540](https://github.com/QubesOS/qubes-core-admin-client/pull/540) | new test fails on main (gzip magic); CPU time of rpm2archive and tar on a cloud VM outside Qubes, 4 repeats of 5 interleaved runs, range of the repeats' medians: `extract_rpm()` 136-154 s -> 8.9-9.9 s, `import_root_img()` 170-182 s -> 38.5-45.3 s, byte-identical results; a real install in the nested Qubes 4.3.2 lab, with the change on dom0's 4.3.36 tools, gave the same root volume |
| qubes-core-admin-client | take power states from the `admin.vm.List` reply when none is cached (after a reconnect) | [QubesOS/qubes-core-admin-client#541](https://github.com/QubesOS/qubes-core-admin-client/pull/541) | `test_013` fails on main (an extra `admin.vm.CurrentState` call), `test_014`/`test_015` guard a cached value and a reply without `state=`; with the mock app and 20 qubes, per reconnect: qvm-start-daemon 19 -> 0 and qui-domains 20 -> 0 `admin.vm.CurrentState` calls; the overlap with draft #445 is named in the text |
| qubes-gui-agent-linux | dummyqbs: grant-share only window backing pixmaps | [QubesOS/qubes-gui-agent-linux#280](https://github.com/QubesOS/qubes-gui-agent-linux/pull/280) | unit test (on `main` 15 checks fail; with the change all 9 cases pass, also merged with #277 and on `release4.3`); bare metal, the qube's real GUI session, 3 stock/patched pairs per load: qube Xorg CPU -34 % (terminal) and -42 to -45 % (GTK images), no temporary grant mapping seen, every window kind identical in dom0 ([`bare-metal/gui/`](bare-metal/gui/RESULTS.md)) |
| qubes-gui-daemon | gui-common: ask for vchan read events only on a full ring | [QubesOS/qubes-gui-daemon#197](https://github.com/QubesOS/qubes-gui-daemon/pull/197) | unit test (`make -C gui-common check`, ASan and UBSan: fails on `main`, passes with the change); bare metal, dom0's `qubes-guid` 4.3.20 with and without the change, 3 pairs: 3002-3003 event-channel interrupts per 3000 pointer moves -> 0-1, 18 functional checks pass with both ([`bare-metal/guid/`](bare-metal/guid/RESULTS.md)) |

All sixteen are open and ready for review, and every commit is signed and passes `policy/qubesos/code-signing`.
`continuous-integration/pullrequest` is green on fourteen of them. On #540 and #541 only the `checks:pylint`
job fails, and it fails the same way on upstream `main` of qubes-core-admin-client:
- CI installs pylint without a version pin. With pylint 4.2.0 (released 2026-12-09), CI's own pylint command reported
  five messages on `main`, in files these PRs do not touch (core-admin: `qubes/api/admin.py`, `qubes/app.py`,
  `qubes/backup.py`, `qubes/storage/lvm.py`, `qubes/vm/qubesvm.py`; core-admin-client:
  `qubesadmin/tests/backup/backupcompatibility.py`), and the same five on each PR tree.
- Before the fix PRs, the last green `checks:pylint` runs in both repositories were from before that release.
- Fix PRs, one per repository: [QubesOS/qubes-core-admin#1008](https://github.com/QubesOS/qubes-core-admin/pull/1008)
  and [QubesOS/qubes-core-admin-client#542](https://github.com/QubesOS/qubes-core-admin-client/pull/542). They adapt
  the flagged code without changing its behaviour, and `checks:pylint` passes on both.
- #1008 was merged on 2026-12-10. #1007 was then rebased onto the new `main` with the same change and commit
  message, and its CI is green. #540 and #541 get the same rebase once #542 is merged.
- The other red jobs on #540 and #541 are allowed to fail: `devel:repro:host-fc41` fails on `main` too, and one
  `devel:repro:vm-forky` run could not reach gitlab.com.

On #707 and #709 `codecov/project` is red (-0.40%) although neither PR adds measured lines (`codecov/patch`: coverage
not affected); #701, another author's PR on the same base, shows the same -0.40%.

Earlier PRs from the same review line, still open: QubesOS/qubes-core-qrexec#257, QubesOS/qubes-core-agent-linux#706,
QubesOS/qubes-vmm-xen#224 (CI green; the libxenvchan fix in it is not on xen-devel yet because that needs the
author's own `Signed-off-by`). Withdrawn on 2026-12-09:
QubesOS/qubes-core-qrexec#258 (maintainers ran the openQA qrexec perf test; on real hardware the exec data tests got
slower, so it cannot become ready for review).

### Waiting for another PR or for more evidence

| Repo | Patch | Why it waits |
|---|---|---|
| qubes-core-admin | qmemman series commits 2-4 (unchanged targets, static-max read, no 0.5 s poll) | follow-ups in the same files as #1006: after maintainers react to it |
| qubes-core-admin | qmemman series commit 5 (reject absurd meminfo values) | its own small robustness PR after #1006 |
| qubes-desktop-linux-manager | disk-space widget: one usage reply per pool | stacked on the first commit of #362 |

Dropped: the qubes-gui-daemon tray-icon tint lookup table (too little benefit for reviewer time) and the
release4.3-only `get_power_state()` change in qubes-core-admin (7 -> 3 libvirt calls, about 0.2-0.3 ms per running
qube and query in a model; `main` already caches the state since #819).
Also dropped after a bare-metal test on Qubes OS 4.3.2: starting the qrexec fork server before autostart in
qubes-gui-agent-linux. The server starts 0.22-0.31 s earlier, but the first window does not appear measurably
sooner, because the app then starts while autostart is still running. `main` (4.4) was not tested
([`bare-metal/forkserver/`](bare-metal/forkserver/RESULTS.md)).

## Ready for a (draft) upstream PR

Review verdicts as of 2026-12-08. What went upstream since, and the final reviewed versions, are under "Upstream
status" above.

| Repo | Patch(es) | What | Tests (pre-fix → post-fix) | Reviews | Applies to |
|---|---|---|---|---|---|
| qubes-core-admin | `patches/qubes-core-admin/qmemman-churn/series-main/0001..0005` (`series-release4.3/` for 4.3; tags `qmemman-series-r4`) | 1 memory balancing: no surplus re-balance on every meminfo update (5 s leading-edge limit, urgent bypasses, growth bypass clamped), 2 skip unchanged targets, 3 read static-max only when needed, 4 request socket without 0.5 s poll, 5 reject absurd meminfo values (robustness of existing code) | 25 fail → 37 pass, then 1 → 39/40/41/42 (both branches); a test guard makes the mutant that caused the lab OOM fail in seconds | Both reviews, 3 rounds → ship as draft PR; round 4 applied their wording corrections only | main, release4.3 |
| qubes-linux-utils | `patches/qubes-linux-utils/filecopy-crc-PRIMARY-slice4-000{1,2}` | file copy: slicing-by-4 CRC-32 (identical values) + 64 KiB chunks | new chunk test fails on upstream; 296,337 equality cases, 7 mutants caught; live lab interop both directions | Both reviews (slice-8 rejected: cache side channel) | main, release4.3 |
| qubes-linux-utils | `patches/qubes-linux-utils/vm-idle-0001-meminfo-writer-do-not-rewrite-swapinfo...` | meminfo-writer: stop rewriting `memory/swapinfo` every 100 ms when no swap is used | 4/5 scenarios fail → pass; lab 269 → 1 writes/30 s | Both reviews: ship | main only (4.3 unaffected) |
| qubes-core-agent-linux | `patches/qubes-core-agent-linux/0001-mount-dirs-do-not-reload-systemd-configuration.patch` (+`release4.3/`) | drop obsolete `systemctl daemon-reload` at every qube boot | 4 fail → 7 pass; lab A/B identical unit states | Both reviews: confirmed | main, release4.3 |
| qubes-core-agent-linux | `patches/qubes-core-agent-linux/vm-idle-0001-Start-the-printer-applet-only-if-the-cups-service-is.patch` | Debian: printer applet only when cups service enabled | packaging + autostart-decision test; lab Debian 13 boots | Both reviews: ship (saving applies to Debian-based qubes) | main, release4.3 |
| qubes-desktop-linux-common | `patches/qubes-desktop-linux-common/000{1,2}` (+`release4.3/`) | skip app-menu runs for auto-cleanup disposables (3→0 / 5→0 runs) | 3 fail → pass; 2 fail → pass; name-reuse race test | Both reviews: confirmed (not run in a live qubesd) | main, release4.3 |
| qubes-core-admin-client | `patches/qubes-core-admin-client/0001-qvm-template-don-t-gzip...` | template install without gzip round trip (`rpm2archive -n`, plain tar; Requires rpm ≥ 4.17) | 7 fail → 145 OK | Both reviews (design and final commit): ship as draft PR | main, release4.3 |
| qubes-core-admin | `patches/qubes-core-admin/0001-tarwriter-check-a-whole-zero-buffer...` | backup sparse scan fast path (byte-identical output) | 3200 != 800 → 15/21 OK | Both reviews: ship as draft PR | main (4.3: test anchor differs) |
| qubes-core-admin-linux | `patches/qubes-core-admin-linux/000{1,2}` | vmupdate: finite progress values only (robustness; values > 100 end parsing at 100 %) + print only changed bars (O(N²) → O(N)); merge together, in order | 3 fail → 48; 14436 ≤ 1212 → 49 | Both reviews: ship as draft PR | main |
| qubes-desktop-linux-manager | `patches/qubes-desktop-linux-manager/0001-qui-updater-ignore-progress-values...` | updater GUI: ignore non-finite progress (robustness) | OverflowError → 92 passed (rebased on upstream 969aa38) | Both reviews: ship as draft PR | main |
| qubes-desktop-linux-manager | `patches/qubes-desktop-linux-manager/dom0-desktop-000{1..4}` | disk-space widget: check new qubes, survive errors, one reply per pool; qui-domains lazy disk usage (survives qubesd restarts) | each new test fails before, passes after; qui 137 → 142 (rebased on upstream 969aa38) | Both reviews: ship as draft PR | main (3 cherry-pick to 4.3; 4th with a context conflict) |
| qubes-core-admin-client | `patches/qubes-core-admin-client/dom0-desktop-0001-app-take-power-states...` | fill empty power-state caches from `admin.vm.List` (never overwrite) | 013 fails → pass; 014 guards no-overwrite | Both reviews: ship as draft PR | main (4.3 needs port + 6543311) |
| qubes-core-qrexec | `patches/qubes-core-qrexec/vm-idle-0001-agent-do-not-wake-up-every-second-when-idle.patch` (+`vm-idle-release4.3-0001-...`; commits 8b65d12 / 7e12797) | qrexec-agent: no idle wakeup (5 context switches in 5 s → 0); SIGTERM still honoured within ms under a request flood (`sigpending()` check) | idle test fails on upstream; flood test fails on the previous version 35/36, passes on this one in every run; child signal state 39/39 identical to upstream (user, root/PAM, fork-server) | Both reviews: ship (one of them suggested the flood fix) | main, release4.3 |
| qubes-core-admin (4.3 only) | `dom0-mgmt/patches/qubes-core-admin-release4.3/0001-vm-query-libvirt-domain-state-once...` | `get_power_state()` 7 → 3 libvirt calls per running qube | 5/7 fail → 7/7 | Both reviews: confirmed | release4.3 |
| qubes-gui-agent-linux | `patches/qubes-gui-agent-linux/gui-0001-dummyqbs-grant-share-only-window-backing-pixmaps.patch` (+`release4.3/`) | qube X driver: grant-share only window backing pixmaps (LAB A/B: Xorg CPU −41 %, kernel −88 %, grant churn → 0) | 15 failed checks → 0 (real driver source against stubs) | submitted after its bare-metal A/B: QubesOS/qubes-gui-agent-linux#280 | main, release4.3 |
| qubes-gui-daemon | `patches/qubes-gui-daemon/gui-0001-gui-common-ask-for-vchan-read-events-only-when-the-r.patch` (+`release4.3/`) | dom0 GUI daemon: non-blocking flush, read notifications only when the ring is full (Xen backend only) | model test: 1000 notifications/1000 messages → 0; both EOF cases restart instead of exiting | Both reviews: ready; bare-metal A/B done ([`bare-metal/guid/`](bare-metal/guid/RESULTS.md)); submitted as QubesOS/qubes-gui-daemon#197 | main, release4.3 |
| qubes-gui-daemon | `patches/qubes-gui-daemon/gui-0002-trayicon-tint-only-the-updated-area-using-a-lookup-t.patch` (+`release4.3/`) | tray-icon tint lookup table + upload only the updated area (byte-identical output) | 3,539,072 extra uploaded pixels → 0; 302 M pixels identical | Both reviews: draft PR (low value) | main, release4.3 |

## Promising but NOT ready (more testing required)

| Repo | Patch | Status / what is missing |
|---|---|---|
| Linux (dom0) | series `patches/platform-linux-xen-blkback-series-v3-1of2-halted-ring-freezable.patch` + `...-2of2-idle-wakeups.patch` (tag `blkback-series-v3`) | 2/2: idle blkback rings wake 0×/s instead of 10×/s (W=1 -Werror clean; lab two-qube tests pass — v2: hostile frontend, resize, freezer; v3: I/O, grant release within 100 ms of expiry as stock, idle). 1/2: a ring halted by a bogus request index no longer blocks the freezer (lab, qube as backend: stock `pm_test=freezer` EBUSY after 20 s; patched rc=0, ring stays halted). Bare metal, dom0 as backend ([`bare-metal/blkback/`](bare-metal/blkback/RESULTS.md)): idle wake-ups per ring 9.62 → 0.020/s (80 rings, 17 qubes) plus about 10/s for the shared resize poll; all functional tests pass; 1/2's freezer failure reproduced with the stock module and fixed. A send kit for the Linux lists is ready (patch 1's `Fixes:` names a6e7af1288ee); it needs the author's sign-off. Not tested: real S3, KASAN/lockdep, a run on mainline or 7.3.x. |
| qubes-linux-kernel / qubes-vmm-xen-stubdom-linux | `patches/qubes-linux-kernel/0001-Skip-PIT-based...`, `patches/qubes-vmm-xen-stubdom-linux/...`, `patches/linux/v*/` | removes ~67 ms PIT calibration per PVH boot (+ stubdomain); applies (dry run) to 7.3.7 / 6.18.62 / 6.6.44; never built or booted. |

| qubes-gui-agent-linux | `audio/patches/qubes-gui-agent-linux/0001-pipewire-rate-limit...` | xrun log rate limit; tested 1000 → 1; add expiry test + reset on stream pause. |
| qubes-gui-agent-xen-hvm-stubdom | `patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh{,-release4.3}.patch` | 3 s VGA refresh without a viewer; syntax-compiled only; needs a stubdomain build + live viewer test. |

## Rejected (kept only for the record)

`patches/qubes-linux-utils/filecopy-crc-REJECTED-slice8-*` (cache side channel), `audio/patches/qubes-gui-daemon/0001-pacat...pa_mainloop` (hangs after reconnect as written), `audio/patches/qubes-gui-agent-linux/0002-...min-quantum` (incomplete; WebRTC risk), the meminfo-writer back-off prototypes (`patches/vm-idle-qubes-linux-utils-*-meminfo-writer-backoff.patch`), blkback v1/v2 (superseded by v3), `dom0-mgmt/patches/qubes-core-admin-main/*` (superseded by the qmemman series), `patches/vm-idle-qubes-core-qrexec-agent-idle-timeout.patch` and `patches/vm-idle-qubes-linux-utils-main-0001-swapinfo-every-tick.patch` (flattened prototypes, superseded).
