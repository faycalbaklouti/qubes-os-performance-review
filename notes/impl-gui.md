# Implementation report: GUI fixes (`gui`)

Inputs: `notes/gui.md` (reviewer), `notes/verify-gui-gemini.md`, `notes/verify-gui-fable.md`; both verifiers'
corrections are applied below. Work dir: `aws:/srv/qubes-lab/runs/perf-broad-20261208/impl/gui/`
(clones `qubes-gui-agent-linux/`, `qubes-gui-daemon/`; scripts `*.sh`; logs `evidence/`; live-lab files `live/`).
Nothing was pushed; no PR or issue was opened; nobody was contacted.

## Changelog

- **Round 2 (after `notes/verify-impl-gui-fable.md` and `notes/verify-impl-gui-gemini.md`; all three commits:
  draft PRs).** Commit messages only, on `main` and `release4.3`; code and trees unchanged (`8c1cc9e`/`c4b8572`
  agent, `3a8e9ff`/`c8d74a7` daemon), so the commit hashes changed:
  agent `2c9f372` → `f826b47` (release4.3 `aecde15` → `2166b2f`); daemon vchan `40c0723` → `cd45fdc`
  (`1006efb` → `00f99c1`); daemon tray `4144c36` → `597b89e` (`21d4a59` → `162f261`, message unchanged, rebased).
  - Agent message shortened to upstream length; details moved to `impl/gui/pr-drafts/`. Microbenchmark corrected:
    3.2–3.6 ms vs 0.55–1.2 ms is allocate+free only (difference 2.0–3.0 ms); the 3.5–5.2 ms saving is
    allocate+write+free (5.5–6.7 ms through gntalloc vs 1.5–2.0 ms with `calloc`). The sentence implying the final
    commit was seen in dom0 is removed (only the reviewer's prototype run was; with the final commit, the dom0
    display and tray icons were never observed). The lab A/B stays "lab only, relative" (Xorg 2.45 % → 1.45 %).
    Test description corrected (below).
  - vchan message: the evidence is a single-threaded model plus compile-only checks, `qubes-guid` was not linked or
    run, no wakeup or CPU saving was measured; the behaviour change on agent close with room in the ring
    (`exit(0)` → `restart_guid`) is stated.
  - PR description drafts with a "Before leaving draft" checklist: `impl/gui/pr-drafts/`.
  - Patches re-exported (same file names); `git am` on fresh `origin/main`/`origin/release4.3` gives the tested
    trees. Unit tests re-run under `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 -- bash
    ./run-all-tests.sh`: exit 0 in 94 s, same results as below (logs in `evidence/` regenerated with the new
    hashes).
- **Round 1**: implementation, tests and lab re-run (the rest of this report).

## Summary

| # | Fix | Repo, branch `perf/gui` (main) | release4.3 | Unit test, before → after | Performance evidence (tier) |
|---|---|---|---|---|---|
| 1 | Grant-share only window backing pixmaps (`CREATE_PIXMAP_USAGE_BACKING_PIXMAP`) | qubes-gui-agent-linux `f826b47` | `2166b2f`, clean cherry-pick, file identical | 15 checks fail → all pass | real-hardware correlation, microbenchmark, reviewer's lab A/B; my lab re-run: Xorg CPU −41 %, kernel −88 %, gntalloc churn 31 MB/s → 0 |
| 2 | Flush the dom0 double buffer with a non-blocking `libvchan_write()` | qubes-gui-daemon `cd45fdc` | `00f99c1`, clean | 1000 events per 1000 messages → 0; EOF case fixed | model test only; not live-tested |
| 3 | Tray tint: upload only the updated area, (min,max) lookup table keyed on `tint_h`/`tint_s` | qubes-gui-daemon `597b89e` | `162f261`, clean | 3,539,072 extra uploaded pixels → 0; 302 M pixels identical | model test + microbenchmark; not live-tested |

Exported patches (`git format-patch`, prefixed `gui-`):

- `patches/qubes-gui-agent-linux/gui-0001-dummyqbs-grant-share-only-window-backing-pixmaps.patch`
  (+ `release4.3/` copy)
- `patches/qubes-gui-daemon/gui-0001-gui-common-ask-for-vchan-read-events-only-when-the-r.patch`
- `patches/qubes-gui-daemon/gui-0002-trayicon-tint-only-the-updated-area-using-a-lookup-t.patch`
  (+ `release4.3/` copies)

All four series were re-applied with `git am` on fresh `origin/main` and `origin/release4.3` worktrees; the
resulting trees equal the tested branches (`8c1cc9e`/`c4b8572` agent, `3a8e9ff`/`c8d74a7` daemon). Upstream
`main` was re-fetched on 2026-12-08 (agent `2ff799a`, daemon `4d8c251`, unchanged since the review).

Reproduce everything: `impl/gui/run-all-tests.sh` (about 90 s; uses the SDK headers in `impl/gui/sdk/`).

Not implemented, as instructed: infinite poll timeouts (refuted by Gemini: crash/destroy detection and the
agent's SIGCHLD check rely on the 1 s wakeup), damage coalescing (not worth it), and the motion position cache
(future work: it needs an `XFlush` on `MSG_CONFIGURE`, seeding of pre-existing windows in `mkghandles()`, a
`wd == NULL` fallback to the round trip, and it can still be stale for one event; Gemini and Fable).

---

## Fix 1 — qubes-gui-agent-linux: grant-share only window backing pixmaps

**Commit** `f826b47` "dummyqbs: grant-share only window backing pixmaps" (release4.3: `2166b2f`).

**Diff** (`xf86-video-dummy/src/dummy_driver.c`, +11 lines in `qubes_create_pixmap()`): after the existing
zero-size early return, `if (hint != CREATE_PIXMAP_USAGE_BACKING_PIXMAP) return fbCreatePixmap(pScreen, width,
height, depth, hint);` with a comment. New `xf86-video-dummy/test/` (Makefile, `driver.c` wrapper that builds the
unmodified driver source into the test, `test-pixmap-grants.c`, `stubs.c`), `.gitignore` entries.

**Test** (`make -C xf86-video-dummy/test check`): the real `dummy_driver.c` is compiled into the test and linked
against stubs of the X server and libxengnttab (`stubs.c` aborts on any X server function outside the pixmap
path). It installs the `CreatePixmap`/`DestroyPixmap` hooks itself, the same way `DUMMYScreenInit()` does (screen
initialisation is not run or tested), and keeps the xf86-qubes-common private in the stub pixmap instead of the
real dix private mechanism. It creates and destroys pixmaps with each usage hint through those hooks, counts `xengntshr_share_pages()`/`xengntshr_unshare()`, checks that window
backing pixmaps (depth 24 and 32) still live in exactly `ceil(stride*h/4096)` granted pages, that every pixmap has
usable pixel memory of the right size (all bytes written under AddressSanitizer), that nothing leaks (also in the
grant-failure path). Built with `-Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all`
for the test files and `-Wall -Werror` + sanitizers for the driver source itself (the driver was never
`-Wextra`-clean: 51 pre-existing warnings, 49 unused parameters, one missing field initializer, one sign comparison; nothing was suppressed, `-Wextra` is
simply not added to upstream code that the regular build does not compile with it). SDK headers are included
as system headers (`xf86.h` itself has an unused parameter).

Unmodified upstream (`origin/main` + only the test files), `evidence/agent-pixmap-test.log`:

```
FAIL: client pixmap (for example a GTK frame): grant pages allocated 1 time(s), expected 0
FAIL: client pixmap (for example a GTK frame): 900 grant pages shared with the GUI domain
FAIL: client pixmap (for example a GTK frame): grant pages released 1 time(s), expected 0
FAIL: client bitmap: grant pages allocated 1 time(s), expected 0
...  (same three lines for scratch pixmap: 4 pages, glyph picture: 1 page, shared pixmap: 64 pages)
ok: window backing pixmap
ok: ARGB window backing pixmap
ok: empty pixmap
  (driver) Failed to allocate 4 grant pages!
ok: window backing pixmap, grant allocation fails
15 check(s) failed
### make check exit status: 2
```

With the fix (`f826b47`):

```
ok: client pixmap (for example a GTK frame)
ok: client bitmap
ok: scratch pixmap
ok: glyph picture
ok: shared pixmap
ok: window backing pixmap
ok: ARGB window backing pixmap
ok: empty pixmap
  (driver) Failed to allocate 4 grant pages!
ok: window backing pixmap, grant allocation fails
all tests passed
### make check exit status: 0
```

release4.3 (`a7528d1` + test → 15 failures; `2166b2f` → all pass); `dummy_driver.c` is byte-identical on both
branches.

**Build with the repository build system** (`build-driver.sh`, `evidence/agent-driver-build.log`): autotools
(`autogen.sh`, `configure`, `make V=1 CFLAGS="-O2 -g -Wall -Werror"`) of `xf86-video-dummy` and
`xf86-qubes-common`, for `origin/main` and `perf/gui`: 0 warnings, both link; the undefined-symbol set of
`dummyqbs_drv.so` is identical before and after (101 entries) and has the same X server and libxengnttab symbols as
Fable's build of this source, which Fable found identical to the installed 4.3.21 driver (the only differences are
libc symbol versions and weak symbols). Caveat: built against Ubuntu 24.04 `xserver-xorg-dev` 21.1.12 headers extracted into
`impl/gui/sdk/` (not installed; Fedora 44 ships 21.1.26). `xorg-macros.m4` came from the Ubuntu `xutils-dev`
package, also only extracted.

**Measurements, by tier** (from the review, with the verifiers' corrections):

- *Real hardware, read-only `/proc`* (one disposable qube on the user's machine that repainted a 2560x1385
  terminal all day — a heavy workload, not a typical desktop, Fable): 100.6 TB through gntalloc in 8.3 days
  (140 MB/s average); Xorg kernel time = 0.43 % + 0.041 %·MB/s (R² 0.96). This is a correlation, not an A/B; there
  is no real-hardware A/B (Fable).
- *Microbenchmark, real hardware*, one 13.4 MB pixmap: allocate+free 3.2–3.6 ms through gntalloc vs 0.55–1.2 ms
  with `calloc` (difference 2.0–3.0 ms); allocate+write once+free 5.5–6.7 ms vs 1.5–2.0 ms (difference about
  3.5–5.2 ms per 13.4 MB frame). `fbCreatePixmap()` → `AllocatePixmap()` uses `calloc`, so
  non-window pixmaps are still zeroed and the earlier `malloc`-based figure (4.4–5.3 ms) overstated the saving
  slightly (Gemini, Fable).
- *Lab A/B (reviewer, nested, relative only, with the reviewer's prototype — same code, other comment)*: Xorg CPU
  4.4 % → 2.5 %, kernel −94 %, gntalloc churn 55 MB/s → 0, live grant mappings 71 → 1. A terminal window rendered
  by that prototype was displayed in dom0. With the final commit, the dom0 display and tray icons were never
  observed.
- *Lab re-run (this session)*: lab only (nested; relative numbers), `evidence/live-ab.log`. Throwaway qube
  `pb-gui-1` (fedora-44-xfce, Xorg 21.1.26, gui-agent 4.3.21), second private Xorg `:1` with a composite-redirect
  client (the reviewer's `ab3.sh` method and its `redirect.py`/`abmeas.py`), `xfce4-terminal` 120x40 doing a full
  redraw 4×/s, 40 s per run, order patched/stock/patched/stock. Drivers: Fable's Fedora-44-header builds — stock
  `baa8202c…` (2ff799a) and patched `68364257…` (2ff799a + the reviewer's prototype). The prototype and commit
  `f826b47` give token-identical preprocessed `dummy_driver.c` (only the `__FILE__` strings of `assert()` differed,
  from my temporary file names; same line numbers), and `objdump` shows the hint comparison only in the patched
  build, so this is the code of the commit.

  | Run | Xorg usr | Xorg sys | Xorg context switches/s | new gntalloc mappings in 40 s | gntalloc index advance | live grant mappings (pages) | terminal CPU |
  |---|---|---|---|---|---|---|---|
  | patched | 1.4 % | 0.1 % | 13 | 0 | 0 | 1 (1128) | 0.8 % |
  | stock | 1.6 % | 0.9 % | 17 | 77 | 31.5 MB/s | 71 (1214) | 0.8 % |
  | patched | 1.3 % | 0.1 % | 13 | 0 | 0 | 1 (1128) | 0.9 % |
  | stock | 1.6 % | 0.8 % | 17 | 100 | 31.1 MB/s | 71 (1214) | 0.8 % |

  Same terminal CPU, so the same work: Xorg CPU 2.45 % → 1.45 % (−41 %), kernel 0.85 % → 0.1 % (−88 %; 0.1 % is
  4 clock ticks in 40 s), context switches −24 %, gntalloc churn 31 MB/s → 0, grant mappings 71 → 1 (the terminal
  window). Consistent with the reviewer's run (−42 %, −94 %, 55 MB/s → 0 with a 160x50 terminal).

  Window kinds under the patched driver (`wincheck.sh`, Fable's `wins.py` on the same private `:1` with composite
  redirection; qube-local, no GUI agent): a normal window (resized, unmapped/remapped, with a client pixmap copied
  in), an ARGB depth-32 window (resized), an override-redirect window (resized) and a shaped window each get exactly
  one grant-backed backing pixmap (173, 65, 33, 38 pages — the same sizes Fable saw with the stock driver through
  the agent), and no other pixmap is granted (stock: the same four plus one 1-page pixmap). GetImage of each
  redirected window (which reads the backing pixmap, the memory the agent sends) returns the same colours with both
  drivers, including the copied client pixmap (`3355ff` at 110,110). Not covered: tray icons (no tray owner without
  the agent) and the display in dom0 — the dom0 desktop session was not logged in after the lab reboot, so no
  `qubes-guid` ran and the agent never started its Xorg; I did not log in or start GUI daemons in dom0.

The commit message is short (upstream style) and keeps one microbenchmark and one lab number, each with its tier; all measurements are in the PR draft `impl/gui/pr-drafts/qubes-gui-agent-linux-dummyqbs-backing-pixmaps.md`.

**Security argument.** Qube-only change (invariant 3): dom0 and `qubes-guid` are unchanged and keep validating
everything. The pixmaps whose grants can reach the GUI daemon are exactly the composite backing pixmaps — both
verifiers re-derived this for xorg-server 21.1.13/21.1.26 (`compNewPixmap()` is the only user of the hint; tray
icons get the embedder's or their own backing pixmap; screen pixmap, XShm, Present, GLX, DRI3 never become a
window pixmap with grants). Those are allocated exactly as before; every other pixmap is no longer granted, so the
GUI domain (dom0 or sys-gui) can map strictly fewer qube pages. Non-window pixmaps are still zero-filled
(`calloc`), so no stale data appears either (the reviewer's "no longer pre-zeroed" caveat was wrong). If a
non-granted pixmap ever reached `dump_window_grant_refs()`, it is refused exactly as the screen pixmap is today
("can't dump window without grant table allocation"), before any reference is taken; the agent sends nothing.

**Regression risks.** Low. Window types beyond a terminal had not been shown live with the patched driver before
this session (Fable's run was cut off by the host OOM); see the lab re-run above. Still recommended: the openQA
GUI tests. Open PR QubesOS/qubes-gui-agent-linux#277 touches the same function and will need a rebase (it then has
far fewer pixmaps to re-share). GPU passthrough with glamor: non-backing pixmaps already were plain memory
pixmaps under glamor (`qubes_create_pixmap()` never chains to `glamor_create_pixmap()`); only the grant memory
behind them goes away.

---

## Fix 2 — qubes-gui-daemon: ask for vchan read events only when the ring is full

**Commit** `cd45fdc` "gui-common: ask for vchan read events only when the ring is full" (release4.3: `00f99c1`).

**Diff.**

- `gui-common/txrx-vchan.c`: new `write_data_nonblock()`. Xen backend (`BACKEND_VMM_xen`):
  `libvchan_set_blocking(false)`, `libvchan_write()`, `libvchan_set_blocking(true)` (the daemon's vchan is
  blocking, set up by `libvchan_client_init()`). Other backends: the old `libvchan_buffer_space()` + write of what
  fits (no side effects there). `write_data()`: skip `double_buffer_append()` for size 0 (removes a
  `memcpy(…, NULL, 0)`, undefined behaviour that UBSan flags in the stock flush path), return early when nothing is
  queued, write as much as fits, keep the rest queued in order; on `-1` with a closed vchan keep the data and return
  so `wait_for_vchan_or_argfd_once()` calls `vchan_at_eof` (= `restart_guid`); other errors exit as before.
- `gui-daemon/Makefile`: `-DBACKEND_VMM_$(VCHAN_BACKEND)` with `VCHAN_BACKEND = $(or $(BACKEND_VMM),xen)` (without
  `BACKEND_VMM` the build uses `vchan.pc`, which only the Xen backend installs). Same convention as
  `shmoverride/Makefile`. No other source in the daemon build tests a `BACKEND_VMM_*` macro (checked).
- `gui-common/Makefile` `check` target, `gui-common/tests/libvchan.h` (the API used, `libvchan_set_blocking()`
  declared only for Xen, like the real headers) and `gui-common/tests/test-txrx-vchan.c`.

**Test** (`make -C gui-common check`, `-Wall -Wextra -Werror -Werror=missing-prototypes
-fsanitize=address,undefined -fno-sanitize-recover=all`): real `txrx-vchan.c` + `double-buffer.c` against a model
of the daemon→agent ring, built once per backend. The Xen model follows libxenvchan
(`libxenvchan_buffer_space()` always requests `VCHAN_NOTIFY_READ`; a write requests it only if the data does not
fit; the agent's read sends one event per request); the socket model has no such requests and blocks only when
the ring is completely full. Checks: (1) 1000 messages (12+16 bytes, agent keeping up, one main-loop pass each):
event requests and events from the agent; (2) 64-byte ring, 3 seeds × 20000 random steps (messages up to 331
bytes, random agent reads, main-loop passes): byte-exact stream, the daemon never blocks inside `write_data()`,
and data is never queued without an armed request or a pending event (no lost wakeup); (3) agent closes the vchan
with the ring full and data queued; (4) agent closes with room in the ring, then a new message: in (3) and (4)
the main loop must call `vchan_at_eof` instead of exiting.

Unmodified upstream (`origin/main` + test files; `evidence/daemon-vchan-test-main.log`). With the default strict
flags it stops at the pre-existing UB: `double-buffer.c:82:5: runtime error: null pointer passed as argument 2`.
With recoverable UBSan (`SANITIZE=-fsanitize=address,undefined`):

```
vchan model: Xen
double-buffer.c:82:5: runtime error: null pointer passed as argument 2, which is declared to never be null
  1000 messages: 3000 event requests, 1000 events from the agent
FAIL: ring with room: no event from the agent per message: the agent sent 1000 events (1.00 per message)
FAIL: ring with room: no event from the agent per message: 3000 event requests (3.00 per message)
ok: full ring: byte order, no blocking, no lost wakeup          (x3 seeds)
ok: agent closes the vchan, ring full: vchan_at_eof is called
EOF
FAIL: agent closes the vchan, new message: vchan_at_eof is called: the daemon exited instead of returning to its main loop
```

The reviewer's prototype (`gui/patches/qubes-gui-daemon-0001-*`, branch `proto/vchan`) reproduces both verifier
findings: the socket build fails (`implicit declaration of function 'libvchan_set_blocking'`, Gemini), and in the
Xen model `FAIL: agent closes the vchan, ring full: ... the daemon exited instead of returning to its main loop`
(Fable).

With the fix (`cd45fdc` alone and `597b89e`), both models:

```
vchan model: Xen
  1000 messages: 0 event requests, 0 events from the agent
ok: ring with room: no event from the agent per message
  seed 1: 1097648 bytes, 18143 writes (18139 partial), 33857 event requests, 18139 events from the agent
ok: full ring: byte order, no blocking, no lost wakeup          (x3 seeds)
ok: agent closes the vchan, ring full: vchan_at_eof is called
ok: agent closes the vchan, new message: vchan_at_eof is called
all tests passed
vchan model: socket
  ... (same checks) ...
all tests passed
```

release4.3: `0542143` + test → same failures; `00f99c1`/`162f261` → all pass
(`evidence/daemon-vchan-test-release4.3.log`).

**Build against the real headers** (`build-daemon-objs.sh`, `evidence/daemon-objs-build.log`): the gui-daemon
Makefile rules (`-Wall -Wextra -Werror -Werror=missing-prototypes …`) compile `txrx-vchan.o`, `double-buffer.o` and
`trayicon.o` against the real `qubes-core-vchan-xen` `libvchan.h` (`BACKEND_VMM` unset and `=xen` →
`-DBACKEND_VMM_xen`) and the real `qubes-core-vchan-socket` `libvchan.h` (current upstream `e1da6da`, still without
`libvchan_set_blocking()`; `=socket` → `-DBACKEND_VMM_socket`): all exit 0 for `perf/gui` and
`perf/gui-release4.3`; the prototype fails for socket. Linking `qubes-guid` was not possible here (no
libvchan-xen/libqubes-pure binaries on the host).

**Measurements.** Single-threaded model plus compile-only checks; `qubes-guid` was not linked or run with this
change and no wakeup or CPU saving was measured (now stated in the commit message and the PR draft). In the model,
with the agent keeping up, stock asks for 3 events per message (two
`write_data()` calls and the main-loop flush) and gets 1 event per message back; the fix gets none. In a
permanently full ring both need about the same number of events (18,140 vs 18,139 for seed 1), as expected.
Lab evidence from the review: `qubes-guid` 235 wakeups/s during 100 motion events/s; how many of those are these
events was not measured (Gemini: the cited 137 "event-channel reads/s" were all `read()`-class syscalls,
including about 100 X11 `recvmsg()` calls). **Not live-tested.**

**Security argument.** dom0 transport only. Nothing the daemon reads from the agent, how it is framed, parsed or
validated changes (invariant 1); no new mapping, no new privilege. The agent signals dom0 less often; the only
case where dom0 needs that signal (data queued for room in the ring) still arms it, and libxenvchan re-reads the
free space after arming, so no wakeup is lost (checked in the model). The daemon still never waits for the agent
in `write_data()`; Fable notes a small robustness gain: the stock code did a *blocking* write after asking for the
free space, which a malicious agent could stall by moving the ring index in between; the new code cannot block
there. The 1 s poll timeout is unchanged.

**Behaviour changes.** (a) Agent closed the vchan while dom0 had queued data and the ring had room: stock exited
in `write_data()` (no `restart_guid`); now the poll path calls `vchan_at_eof` like in every other EOF case.
(b) Ring full: unchanged (stock already reached `vchan_at_eof`; the prototype exited — Fable's finding, fixed and
tested). (c) Socket backend: same write logic, single write of what fits instead of a loop (equivalent: its write
never returns less than requested when that fits), and the same EOF handling.

**Regression risks / still required before upstreaming** (Fable, Gemini): live tests of a large clipboard paste
into a qube (the reason for the double buffer), agent restart while the ring is full, a paused qube, and normal
input; measure `qubes-guid` wakeups per input event on real hardware.

---

## Fix 3 — qubes-gui-daemon: tray tint of the updated area only, with a lookup table

**Commit** `597b89e` "trayicon: tint only the updated area, using a lookup table" (release4.3: `162f261`).

**Diff** (`gui-daemon/trayicon.c`): `tint_tray_and_update()` creates a `w×h` pixmap, uploads only
`(x, y, w, h)` of the shared image to `(0, 0)` and reads it back from `(0, 0)`; per pixel `tint_pixel()` looks up
`tint_table[min][max]`. `update_tint_table()` (re)computes the 256×256 table (256 KiB, only the `min ≤ max`
half is filled/used) with the same `rgb_to_hls()`/`hls_to_rgb()` calls whenever `tint_h`/`tint_s` differ from the
values it was built for (Gemini's correction for open PR qubes-gui-daemon#187, SIGHUP reload); if `calloc` fails it
falls back to the per-pixel conversion (no new exit path). `TRAY_BACKGROUND` mode unchanged (it needs pixel (0,0)
of the whole icon). Tests: `gui-daemon/tests/test-trayicon.c`, `check` target in `gui-daemon/Makefile` (same
`extra_cflags` as the daemon: `-Wall -Wextra -Werror -Werror=missing-prototypes`, plus sanitizers).

**Test** (`make -C gui-daemon check`): the real `trayicon.c` is built into the test, which plays the X server with
bounds checks like the server's (ShmPutImage source inside the shared image, GetImage inside the pixmap,
PutImage inside the window; new pixmaps contain garbage). (1) 2000 random partial updates of a 48×40 icon:
uploaded pixels beyond the updated area, size of the temporary pixmap, one pixmap/one GetImage per update, and
every window pixel (updated area = per-pixel reference, rest unchanged); (2) tint parameters changed through
`init_tray_tint()` and directly (`tint_h = 0.75, tint_s = 0.3`); (3) all 2^24 colours × the 8 Qubes label colours
(`0xcc0000 … 0x000000` from qubes-core-admin) + one light colour × reduced saturation off/on = 301,989,888 pixels
through `tint_tray_and_update()`, compared with `rgb_to_hls()`→`hls_to_rgb()` per pixel; plus the white hack.
Run under `systemd-run --user --scope -p MemoryMax=4G` (it needs a few MB; about 13 s with sanitizers).

Unmodified upstream (`origin/main` + test files; `evidence/daemon-tray-test-main.log`):

```
  2000 updates: 3539072 pixels uploaded beyond the updated areas
FAIL: only the updated area is uploaded and tinted: 3539072 pixels uploaded beyond the updated areas
FAIL: only the updated area is uploaded and tinted: 2000 temporary pixmaps larger than the updated area
ok: tint follows changed parameters
  301989888 pixels (2^24 colours x 9 labels x 2), 0 wrong
ok: all colours tinted as by the per-pixel conversion
2 check(s) failed
```

Reviewer prototype (`proto/tray`): `FAIL: tint follows changed parameters: 65536 wrong pixels after tint_h and
tint_s changed` (its file-static table is only reset in `init_tray_tint()`), everything else ok.

With the fix (`597b89e`):

```
  2000 updates: 0 pixels uploaded beyond the updated areas
ok: only the updated area is uploaded and tinted
ok: tint follows changed parameters
  301989888 pixels (2^24 colours x 9 labels x 2), 0 wrong
ok: all colours tinted as by the per-pixel conversion
all tests passed
```

release4.3: same (`evidence/daemon-tray-test-release4.3.log`).

**Measurements.** Microbenchmark of a copy of the functions (reviewer, re-run by Gemini): about 25 → 1–2 ns per
pixel, 55 → 2.5 µs per 48×48 update; table build 0.2–0.6 ms once. In the test, stock uploaded 3.54 M pixels more
than needed for 2000 random updates (about 1,770 extra pixels per update of a 48×40 icon). Not measured live; it
only matters for animated tray icons. Lowest priority of the three.

**Security argument.** dom0 code, but the same validation: `do_shm_update()` clamps `(x, y, w, h)` to the
window and the shared image and calls this only for `w > 0 && h > 0`, so the smaller request stays inside the
image. As before, the pixels are copied once from shared memory into a private pixmap and tinted there; no
second read of qube-controlled memory, no new mapping (the remaining GetImage round trip stays: avoiding it would
need the daemon to map qube memory, rejected under invariant 1). The output pixels are bit-identical (shown above
through the real file for all colours), so tray-icon tinting as a security indicator is unchanged.

---

## Verifier corrections and how they were handled

| Source | Correction | Handling |
|---|---|---|
| Gemini, Fable | `AllocatePixmap()` uses `calloc`: non-window pixmaps stay zeroed; the `malloc` microbenchmark overstated the saving | Commit message and security argument updated; saving stated as 3.5–5.2 ms per 13.4 MB frame |
| Fable | Headline numbers come from one unusual qube; no real-hardware A/B; "11–14 %" extrapolated; 4K-frame mmap claim wrong | Commit message says "a heavy workload, not a typical desktop" and "no A/B on real hardware"; the other claims are not repeated |
| Fable | End-to-end evidence thin (tray, ARGB, override-redirect, resize never live with the patched driver) | Normal/resized/remapped, ARGB, override-redirect and shaped windows checked in the qube with the patched driver (one grant-backed backing pixmap each, same contents as stock); tray icons and the dom0 display still unchecked (no dom0 desktop session after the lab reboot); openQA GUI tests still recommended |
| Fable, Gemini | Open PR #277 touches the same function | Mentioned in the PR draft |
| Gemini | `libvchan_set_blocking()` missing in the socket backend | Guarded with `BACKEND_VMM_xen` (Makefile define); socket build and socket model tested |
| Fable | Prototype exits in `write_data()` on EOF with a full ring | Return and let the poll path call `vchan_at_eof`; tested (and the ring-with-room case) |
| Gemini, Fable | "137 event-channel reads/s" misattributed; saving not measured | The PR draft cites only the 235 wakeups/s, as a problem observation with that caveat; commit message and PR say "no wakeup or CPU saving was measured" |
| Gemini | Key the tint table on `(tint_h, tint_s)` (PR #187 reload) | Implemented and tested (the prototype fails that test) |
| Fable | Reporter's tint proof was a standalone model | Equivalence now shown through the real `trayicon.c` |
| Gemini, Fable (round 2) | Microbenchmark sentence mixed allocate+free with allocate+write+free | Corrected in commit message, report and PR draft |
| Fable (round 2) | Commit message implied the final commit was observed in dom0 | Removed; attributed to the reviewer's prototype run in the report and PR draft |
| Fable (round 2) | Test does not run `DUMMYScreenInit()` and stubs the private storage | Test description corrected (report, PR draft) |
| Fable (round 2) | Agent commit message too long | Shortened; details in the PR draft |
| Fable (round 2) | vchan: evidence is a single-threaded model plus compile-only; behaviour change on close belongs in the PR | Stated in the commit message and PR draft |
| Fable (round 2) | vchan commit bundles several changes | PR draft offers a split (NULL `memcpy` fix, Makefile define) |
| Gemini | Infinite poll timeouts unsafe | Not implemented |
| Gemini, Fable | Motion cache needs XFlush/seeding/fallback | Not implemented (future work) |

Side observations, not changed here: Fable's pre-existing `dump_window_grant_refs()` reference leak for oversized
windows (`qubes.c:629` before the size check; source reading only, no security impact demonstrated); the stock
`write_data(NULL, 0)` → `memcpy(…, NULL, 0)` UB is removed by fix 2 as a side effect.

## Lab notes

- Lab: nested Qubes OS 4.3.2. It had been OOM-killed at 05:15 UTC (another session) and rebooted by the
  coordinator; dom0 was reachable and idle at 06:02 UTC (load 0.14, 2.4 GB free). The leftover `pb-verify-gui-1`
  no longer existed. Package versions, not updated (lab rules: no installs in dom0 or templates), so freshness
  against `latest` + `security-testing` is **not verified**: dom0 `qubes-gui-daemon-4.3.18-1.fc41`,
  `xen-4.19.6-6.fc41`; template `fedora-44-xfce` `qubes-gui-agent-4.3.21-1.fc44`,
  `xorg-x11-server-Xorg-21.1.26-1.fc44`, `xen-libs-4.21.2-6.fc44`.
- One throwaway qube `pb-gui-1` (AppVM, fedora-44-xfce, red, 400/1500 MB, no netvm), created 06:07 and removed
  06:31 UTC (`qvm-remove -f`; `qvm-check`: non-existent). Files only in its `/tmp` and in dom0 `/tmp/pbg-d0`
  (removed). No package installs. Nothing else was touched, except:
- **Mistake, disclosed:** at 06:04:52 UTC a check command of mine (`qvm-run -p --no-gui fedora-44-xfce true`)
  started the shared template `fedora-44-xfce`, which had been halted. I shut it down cleanly at 06:05:54 UTC
  (`qvm-shutdown --wait`); it is halted again. Nothing was run in it except `true`, but its boot may have
  written logs to its root volume (and a few MB to the lab qcow2).
- My first attempt to run the A/B through the real GUI agent (`live/variant.sh`, `live/e2e.sh`) failed because
  the agent never starts Xorg without a `qubes-guid` connected (`measure.py` found no Xorg); those runs produced
  no data. The A/B was then done
  on a private Xorg `:1` (`live/ab.sh`, `live/wincheck.sh`).
- AWS host: the tint test (a few MB) ran under `systemd-run --user --scope -p MemoryMax=4G`; nothing else needs
  much memory. Builds and tests write only under `impl/gui/` (30 MB, mostly the two clones; scratch build trees
  removed after the last run).

## Files

- PR description drafts: `impl/gui/pr-drafts/qubes-gui-agent-linux-dummyqbs-backing-pixmaps.md`,
  `qubes-gui-daemon-vchan-nonblocking-flush.md`, `qubes-gui-daemon-trayicon-tint.md`.
- Branches (in `impl/gui/<repo>`): `perf/gui`, `perf/gui-release4.3`; prototypes for comparison: `proto/vchan`,
  `proto/tray` (qubes-gui-daemon).
- Scripts: `run-all-tests.sh` (runs the five below), `run-agent-test.sh`, `build-driver.sh`,
  `run-daemon-vchan-test.sh`, `run-daemon-tray-test.sh`, `build-daemon-objs.sh`.
- Logs: `evidence/agent-pixmap-test.log`, `agent-driver-build.log`, `daemon-vchan-test-main.log`,
  `daemon-vchan-test-release4.3.log`, `daemon-tray-test-main.log`, `daemon-tray-test-release4.3.log`,
  `daemon-objs-build.log`, `live-ab.log`.
- SDK (extracted Ubuntu 24.04 packages, not installed): `sdk/root/`, `sdk/pkgconfig/` (stub `.pc` files for
  `libxcvt`, `dri`; vchan `.pc` files pointing at the real headers in `src/`).
