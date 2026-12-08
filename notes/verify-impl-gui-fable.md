# Adversarial verification of the final GUI commits (`impl-gui`, verifier: fable)

Verifier: `anthropic/claude-fable-5-2`, 2026-12-08. Scope: the three final commits described in
`notes/impl-gui.md` (design was reviewed before in `notes/verify-gui-fable.md` / `verify-gui-gemini.md`).
The lab was **not** used. Nothing under `impl/gui/` was modified: I worked on copies in
`verify/impl-gui-fable/` (copies of both `.git` directories, the five scripts, a symlink to `impl/gui/sdk`).
Nothing was pushed, no PR or issue opened, nobody contacted.

## Verdicts

| # | Commit | Verdict | Draft PR |
|---|---|---|---|
| 1 | qubes-gui-agent-linux `2c9f372` (release4.3 `aecde15`): grant-share only window backing pixmaps | **CONFIRMED-WITH-CORRECTIONS** (wording only; code correct) | **ship as draft** |
| 2 | qubes-gui-daemon `40c0723` (release4.3 `1006efb`): non-blocking flush of the double buffer | **CONFIRMED-WITH-CORRECTIONS** (code and build correct; evidence is a model plus compile-only, `qubes-guid` was never linked or run) | **ship as draft, marked "not live-tested"** |
| 3 | qubes-gui-daemon `4144c36` (release4.3 `21d4a59`): tray tint of the updated area with a lookup table | **CONFIRMED** (low value, correct) | **ship as draft** (lowest priority) |
| 4 | Re-run of `run-all-tests.sh` | **REPRODUCED** under a 4 GiB cgroup cap; `prlimit --as` cannot be used (see below) | — |

No finding blocks a draft PR. None of the three is proven ready to merge: see "Before leaving draft".

Freshness (unauthenticated api.github.com, 2026-12-08): upstream heads are still the bases used —
agent `main` `2ff799ab`, `release4.3` `a7528d15`; daemon `main` `4d8c2519`, `release4.3` `0542143e`.
No open upstream PR duplicates any of the three (agent #277 and daemon #187/#190 touch nearby code, as the
report says). Exported patches equal the commits (`git patch-id --stable`: agent `47f3e9840789` for commit,
`patches/` and `patches/release4.3/`; daemon `c65560cbcfdd` and `8d33c9bbf14d` likewise).
`dummy_driver.c`, `gui-common/` and `trayicon.c` are identical on the `main` and `release4.3` variants.

## 1. Agent `2c9f372`

Checked in `xf86-video-dummy/src/dummy_driver.c` at the commit:

- **The change is exactly "non-BACKING usage → `fbCreatePixmap`"** (lines 909–918): one `if (hint !=
  CREATE_PIXMAP_USAGE_BACKING_PIXMAP) return fbCreatePixmap(pScreen, width, height, depth, hint);` placed after the
  existing zero-size early return. `git diff origin/main perf/gui` outside `test/`: 11 lines in this file plus
  2 `.gitignore` lines. Nothing else.
- **Destroy path handles both kinds** (`qubes_destroy_pixmap()`, 1024–1049): it frees the grant private only if
  `xf86_qubes_pixmap_get_private()` is non-NULL and `refcnt == 1`, then chains to the saved hook. A plain pixmap
  has a NULL private (the key is a pointer-sized dix private, zeroed at allocation); stock code already relied on
  this for zero-sized pixmaps, scratch headers and the screen pixmap. No double free, no leak: the private is set
  in exactly one place (line 930) and only for granted pixmaps; error paths are unchanged.
- **Private lookups are safe**: the only other reader is `dump_window_grant_refs()`
  (`xf86-input-mfndev/src/qubes.c:621-627`), which refuses a NULL private before taking a reference. No other
  code in the repository creates pixmaps or reads the private (grep over `*.c`/`*.h`).
- **The unit test uses the real driver source**: `test/driver.c` does `#include "../src/dummy_driver.c"`; the
  Makefile depends on that file; the pre-fix run uses the unmodified upstream file (blob `d8b1a9f`) and fails
  15 checks, the post-fix run (blob `b81c72a`) passes. Reproduced, see section 4.
- **Extra cases I added** (`verify/impl-gui-fable/extra-agent-test.c`, appended to the commit's test, built with
  ASan+UBSan; log `verify/impl-gui-fable/evidence/verify-extra.log`): a backing pixmap and a plain pixmap with two
  references each (pages released only by the last `DestroyPixmap`, exactly once); a window dump in flight
  (`xf86_qubes_pixmap_add_to_list()` then destroy: pages stay until `remove_list_head()`); six pixmaps of mixed
  kinds destroyed in another order; hooks still installed afterwards. Result: `ok: VERIFY-EXTRA ...`,
  `all tests passed`. This is unchanged code, but it confirms that both kinds coexist correctly.
- Security: qube-side only; dom0 code is untouched. The GUI domain can map fewer pages than before.

Corrections (none changes the verdict):

1. The report says the test drives the hooks "as `DUMMYScreenInit()` installs them". The test does **not** call
   `DUMMYScreenInit()`: `test_init_screen()` in `test/driver.c` installs the two hooks itself (three lines copied
   from 1181–1186), and the dix private storage of `xf86-qubes-common` is replaced by a struct field. So the test
   covers `qubes_create_pixmap()`/`qubes_destroy_pixmap()`/the private free logic, not screen init and not the real
   private mechanism. Say so.
2. The commit message sentence "A terminal window rendered by the patched driver was displayed in dom0 through
   the normal agent and GUI daemon path" comes from the reviewer's earlier run with the prototype (`notes/gui.md`),
   which neither the implementer nor a verifier repeated. The code is the same (the prototype's hunk differs from
   the commit only in its comment), but attribute it. With the final commit, the dom0 display and tray icons were
   never observed; window kinds were checked inside the qube only.
3. The lab A/B is small in absolute terms: Xorg 2.45 % → 1.45 % CPU at 0.1 % resolution (4 ticks in 40 s), nested.
   Arithmetic re-done from `evidence/live-ab.log`: −41 %, kernel −88 %, context switches −24 %: correct. Keep
   "lab only, relative". There is still no A/B on real hardware.
4. The test is not run by any existing build or CI target, and was built against Ubuntu 21.1.12 SDK headers
   (Fedora 44 has 21.1.26). The commit message is far longer than upstream usually accepts; move the
   measurements to the PR text.
5. Not re-checked by me: the "51 pre-existing `-Wextra` warnings" count, the driver hashes of the live run.

## 2. Daemon `40c0723`

- **Makefile define** (`gui-daemon/Makefile:23-32`): `VCHAN_BACKEND = $(or $(BACKEND_VMM),xen)`,
  `-DBACKEND_VMM_$(VCHAN_BACKEND)`. Checked every build entry point:
  - rpm: `rpm_spec/gui-daemon.spec.in:146` `make all all-selinux BACKEND_VMM=@BACKEND_VMM@` → `xen`.
  - deb: `debian/rules` `make all` (unset) → `vchan.pc` → `xen`. Correct because `vchan.pc` exists only as a
    symlink to `vchan-xen.pc` (`qubes-core-vchan-xen/vchan/Makefile.linux:50`, `debian/libvchan-xen-dev.install`);
    the socket backend installs only `vchan-socket.pc` (its upstream `Makefile:16`).
  - Arch: `archlinux/PKGBUILD.in:38` `BACKEND_VMM=xen`. CI (`.gitlab-ci.yml`) builds these three.
  - Socket or any other backend name: the `#else` branch, which is the old `libvchan_buffer_space()` logic, so an
    unknown backend falls back to the old behaviour instead of failing.
  - My own check with the real headers (`verify-extra.log`): `txrx-vchan.o` references
    `libvchan_set_blocking libvchan_write` for unset and `xen`, and `libvchan_buffer_space libvchan_write` for
    `socket`; all three compile with the daemon's `-Wall -Wextra -Werror`.
  - `libvchan_set_blocking()` exists in qubes-core-vchan-xen since 4.1.x (present in `v4.1.13`, `v4.2.0`,
    `release4.2`, `main`; absent in `v4.1.0`), so R4.3 builds have it. No other source or header in the daemon
    build tests a `BACKEND_VMM_*` macro.
  - Pre-existing, not new: object files are not rebuilt when `BACKEND_VMM` changes between two `make` runs.
- **Closed vchan** (`gui-common/txrx-vchan.c:103-125`): on `-1` from the write with `!libvchan_is_open()` the
  function returns without `double_buffer_substract()`, so the data stays queued; the next
  `wait_for_vchan_or_argfd_once()` sees the closed vchan and calls `vchan_at_eof` (`restart_guid`). Other errors
  still go to `handle_vchan_error()` and exit. No loop in the daemon calls `write_data()` repeatedly without
  returning to the poll (`double_buffer_*`/`libvchan_write` are used only in this file), so nothing can spin.
  Signal handlers only set flags, so the blocking flag cannot be left cleared. The vchan is created with the
  synchronous `libvchan_client_init()` (`xside.c:5328`), so `libvchan_set_blocking()` cannot hit its
  `abort()` for an unfinished async connection.
- **Against libxenvchan** (`/srv/qubes-lab/tcb/xen-4.19/tools/libs/vchan/io.c`): the non-blocking branch of
  `libxenvchan_write()` calls `fast_get_buffer_space(size)`, which requests `VCHAN_NOTIFY_READ` only if the data
  does not fit and then re-reads the free space; it writes at most the free space, which `raw_get_buffer_space()`
  bounds by the ring size even if the agent corrupts the indices. So a malicious agent gets no new capability:
  it can still only refuse to read (the 10 MB `BUFFER_SIZE_MAX` exit is unchanged) or close the vchan (restart,
  as before). The stock blocking write after a separate free-space query could be made to wait by the agent; the
  new code cannot. That gain is real but small (one per-qube process).
- **No validation change**: the diff of `txrx-vchan.c` touches only `write_data()` and adds
  `write_data_nonblock()`; `read_data()` and everything in `xside.c` are untouched.
- **NULL `memcpy`**: `if (size != 0) double_buffer_append(buf, size);` — a zero-size append was a no-op apart
  from `memcpy(dst, NULL, 0)`; negative sizes still reach the existing size check. Correct. The stock UB is
  reproduced by the pre-fix run (`double-buffer.c:82:5: runtime error: null pointer passed as argument 2`).

Corrections:

1. Evidence tier: a single-threaded **model** of the ring plus **compile-only** checks. `qubes-guid` was never
   linked or run with this change. The "no lost wakeup" result of the model cannot show the real race (agent
   reading between the request and the re-read); that part rests on reading `fast_get_buffer_space()`. The
   report and commit message say "model" and "not live-tested"; the PR must keep that wording, and must not
   claim any wakeup or CPU saving as measured.
2. Behaviour change to point out to maintainers: agent closes the vchan while the ring has room and dom0 writes
   → before `exit(0)` in `write_data()`, now `restart_guid` like every other end-of-vchan case. Reasonable, but
   it is a change in a dom0 daemon and belongs in the PR description, not only in the commit body.
3. The commit bundles the write change, the end-of-vchan change, the UB fix, a Makefile define and tests.
   Maintainers may ask for a split; the end-of-vchan change is needed by the write change, the rest is separable.

## 3. Daemon `4144c36`

- **Table rebuilt on change** (`gui-daemon/trayicon.c:230-253`): `update_tint_table()` is called on every
  update and recomputes when `tint_table_h != g->tint_h || tint_table_s != g->tint_s`. The test changes the
  values both through `init_tray_tint()` and by direct assignment; the reviewer's prototype fails that test
  (65536 wrong pixels), the commit passes. `tint_h`/`tint_s` cannot be NaN (`rgb_to_hls()` returns 0 for grey).
- **Upload bounds**: the new `put_shm_image(g, pixmap, vm_window, x, y, w, h, 0, 0)` uses the same source
  rectangle as the ordinary window path two lines below its caller
  (`xside.c:2765`: `put_shm_image(..., x, y, w, h, x, y)`), after the same clamps to the shared image
  (`xside.c:2688-2702`) and only for `w > 0 && h > 0`. The temporary pixmap is `w×h` and is read back at
  `(0, 0, w, h)`, always inside it. The X server checks the source rectangle against the segment in any case.
  No second read of qube memory, no new mapping.
- **Same pixels**: lightness depends only on the smallest and largest channel
  (`rgb_to_hls()`: `l = (minc+maxc)/2.0`), and the table is filled by the same two functions. Besides the
  commit's sanitizer build I ran the 301,989,888-pixel comparison with the production optimisation level and
  with FMA contraction allowed (`-O2`; `-O2 -march=x86-64-v3`; `-O3 -march=x86-64-v3 -ffp-contract=fast`):
  0 wrong pixels each (`verify-extra.log`).
- **Test is meaningful**: real `trayicon.c` is included; the X model rejects out-of-range ShmPutImage, GetImage
  and PutImage, fills new pixmaps with garbage, and checks every window pixel including the untouched ones.
- Notes: the table costs 256 KiB per `qubes-guid` process that tints a tray icon (allocated lazily, fallback to
  the old per-pixel path if `calloc` fails). Benefit is not measured live and matters only for animated icons.

## 4. Test re-run

- `prlimit --as=4294967296 -- bash run-all-tests.sh` **does not work**: AddressSanitizer needs to reserve about
  14 TiB of address space, so every sanitizer binary aborts
  (`ReserveShadowMemoryRange failed while trying to map 0xdfff0001000 bytes. Perhaps you're using ulimit -v`)
  and all 17 `make check` runs exit 2 regardless of the code. That run is kept only as
  `verify/impl-gui-fable/evidence-prlimit-as-INVALID/`; it says nothing about the commits.
- Valid run: `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 -- bash ./run-all-tests.sh`
  (a resident-memory cap): exit 0, 94 s, peak RSS 351 MB. Logs in `verify/impl-gui-fable/evidence/`.
  Five of seven logs are byte-identical to `impl/gui/evidence/`; the other two differ only in the build path
  (driver `.so` hash, a compiler command line).

| Suite | Before (upstream + test files only) | After |
|---|---|---|
| Agent pixmap test, `main` `2ff799a` / `release4.3` `a7528d1` | 15 checks failed, exit 2 | `2c9f372` / `aecde15`: all passed, exit 0 |
| Driver autotools build `-Wall -Werror` | 0 warnings, 101 undefined symbols | 0 warnings, same 101 symbols (lists identical) |
| Daemon vchan test, `main` `4d8c251` | strict: stops at the NULL `memcpy`; recoverable UBSan: 3000 requests, 1000 events per 1000 messages, exits on end-of-vchan with a new message | `40c0723` and `4144c36`: 0 requests, 0 events, all passed for the Xen and socket models |
| Daemon vchan test, `release4.3` `0542143` | same failures | `21d4a59`: all passed |
| Prototype `proto/vchan` | socket build fails (`libvchan_set_blocking`), exits on end-of-vchan with a full ring | — |
| Daemon tray test, `main` / `release4.3` | 3,539,072 extra pixels uploaded, 2 checks failed | 0 extra, 301,989,888 pixels identical, all passed |
| Prototype `proto/tray` | 65536 wrong pixels after `tint_h`/`tint_s` change | — |
| Daemon objects with real vchan headers | — | unset/`xen` → `-DBACKEND_VMM_xen`, `socket` → `-DBACKEND_VMM_socket`, all exit 0 |

## Before leaving draft (not blockers for opening a draft PR)

1. Agent: one real GUI session with the patched driver (dom0 display, tray icon, ARGB, override-redirect
   menus, resize) and the openQA GUI tests; an A/B on real hardware if a speed-up is to be claimed.
2. Daemon vchan change: link and run `qubes-guid` on Xen; paste a clipboard larger than the ring; kill and
   restart the agent with the ring full and with room; pause the qube; count `qubes-guid` wakeups per input
   event before and after on real hardware.
3. Tray tint: one animated tray icon in tint mode, visually and with the label colour changed.
4. PR texts: keep each number with its tier (real-hardware correlation, microbenchmark, nested lab, model);
   state "not live-tested" for both daemon commits; shorten the agent commit message.

## What I did not do

No lab or dom0 access, no live run of any of the three changes, no re-run of the microbenchmarks or of the
live A/B. Package freshness of the lab is irrelevant to this review and stays unverified, as the report says.
Cleanup: `verify/impl-gui-fable/scratch/` (build trees) removed; scripts, logs and the two small repository
copies kept.
