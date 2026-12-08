# Adversarial Verification Report — Area `impl-gui` (`gemini`)

Reviewed report: `/srv/qubes-lab/runs/perf-broad-20261208/notes/impl-gui.md`
Prior design reviews: `notes/verify-gui-fable.md`, `notes/verify-gui-gemini.md`
Repositories & branches checked under `/srv/qubes-lab/runs/perf-broad-20261208/impl/gui/`:
- `qubes-gui-agent-linux`: `perf/gui` (`2c9f372`, base `origin/main` `2ff799a`), `perf/gui-release4.3` (`aecde15`, base `origin/release4.3` `a7528d1`)
- `qubes-gui-daemon`: `perf/gui` (`40c0723`, `4144c36`, base `origin/main` `4d8c251`), `perf/gui-release4.3` (`1006efb`, `21d4a59`, base `origin/release4.3` `0542143`)
- Exported patches: `patches/qubes-gui-agent-linux/{,release4.3/}gui-0001-*.patch`, `patches/qubes-gui-daemon/{,release4.3/}gui-{0001,0002}-*.patch`

Method: line-by-line diff & surrounding-code audit, build-system propagation checks (RPM spec, Debian rules, Arch PKGBUILD, socket backend, GitLab CI), clean `git am` tree-equality verification, and pre/post unit-test re-execution on AWS under `prlimit --as=4294967296` (and full ASan+UBSan under `MemoryMax=4G`). The live Qubes lab was **not** touched.

---

## Summary Verdict Table

| Commit (`main` / `release4.3`) | Verdict | Draft PR Verdict | Key Findings / Required Corrections |
|---|---|---|---|
| **1.** `qubes-gui-agent-linux` `2c9f372` / `aecde15`<br>*dummyqbs: grant-share only window backing pixmaps* | **CONFIRMED-WITH-CORRECTIONS** | **SHIP (Draft PR)** | Code, destroy/free paths, NULL `priv` safety, and real-source unit test (`15` checks fail pre-fix -> `0` post-fix) are **correct**. **Correction (commit message & `impl-gui.md:89-91`):** microbenchmark prose says *"costs 3.2-3.6 ms, against 0.55-1.2 ms for calloc() ... saves about 3.5-5.2 ms"*; `3.2-3.6` vs `0.55-1.2` is untouched alloc+free (diff `2.0-3.0 ms`), while `3.5-5.2 ms` is alloc+write+free (`5.5-6.7` vs `1.5-2.0 ms`). Fix that sentence before opening the PR. |
| **2.** `qubes-gui-daemon` `40c0723` / `1006efb`<br>*gui-common: ask for vchan read events only when the ring is full* | **CONFIRMED** | **SHIP (Draft PR — hold merge until live-tested)** | `-DBACKEND_VMM_<backend>` is right across every build path (RPM spec, `debian/rules`, Arch `PKGBUILD`, `BACKEND_VMM=socket`, GitLab CI). Closed-vchan write returns `size` and keeps queued data so `wait_for_vchan_or_argfd_once()` invokes `vchan_at_eof` (`restart_guid`) in both full-ring and room-in-ring EOF cases. Inbound validation untouched; `memcpy(dst, NULL, 0)` UB fixed. Model-tested only: run live clipboard-backpressure, paused-qube, and agent-restart tests before marking ready for review. |
| **3.** `qubes-gui-daemon` `4144c36` / `21d4a59`<br>*trayicon: tint only the updated area, using a lookup table* | **CONFIRMED** | **SHIP (Draft PR)** | LUT is keyed on `(tint_table != NULL, tint_table_h, tint_table_s)` (safe even when initial label is black/gray `(0.0, 0.0)` and across `SIGHUP` reloads / PR `#187`). Damaged-area `(x, y, w, h)` is strictly clamped to `w > 0 && h > 0`, `x + w <= image_width`, `y + h <= image_height` by sole caller `do_shm_update()`. Real-source unit test proves `0` mismatches across `301,989,888` pixels and catches the stale-cache prototype. |

All 6 exported patches apply cleanly via `git am` onto fresh `origin/main` and `origin/release4.3` worktrees with `0` diff lines against the tested branches (`8c1cc9e` / `c4b8572` agent; `3a8e9ff` / `c8d74a7` daemon).

---

## Detailed Checks

### 1. Agent Commit `2c9f372` (`release4.3`: `aecde15`)
**Verdict: CONFIRMED-WITH-CORRECTIONS — SHIP for Draft PR (after 1-line commit-message arithmetic fix)**

- **Exact `fbCreatePixmap` delegation (`xf86-video-dummy/src/dummy_driver.c:906-918`):**
  - Immediately after `if (width == 0 || height == 0 || depth == 0) return fbCreatePixmap(pScreen, width, height, depth, hint);`, lines `917-918` add:
    ```c
    if (hint != CREATE_PIXMAP_USAGE_BACKING_PIXMAP)
        return fbCreatePixmap(pScreen, width, height, depth, hint);
    ```
  - All 5 arguments pass through unaltered; `AllocatePixmap()` (`dix/pixmap.c:118`) zeroes both `PixmapRec`/`devPrivates` and inline pixel storage via `calloc`.
- **Destroy/free paths & `priv` lookup safety (no leak, no double-free):**
  - *`priv` lookup:* `xf86_qubes_pixmap_register_private()` (`xf86-qubes-common/xf86-qubes-common.c:5-8`) registers `PRIVATE_PIXMAP` with `size = 0`. For non-BACKING pixmaps, the pointer slot in `pixmap->devPrivates` is zeroed by `AllocatePixmap()` and never set, so `xf86_qubes_pixmap_get_private(pixmap)` (`dixLookupPrivate`, `sdk/.../xorg/privates.h:162-168`) deterministically returns `NULL`.
  - *Non-BACKING destroy (`dummy_driver.c:1025-1049`):* `qubes_destroy_pixmap()` checks `assert(pixmap->refcnt > 0)`, gets `priv == NULL`, skips `xf86_qubes_free_pixmap_private()`, and unwraps/calls/rewraps `dPtr->DestroyPixmap(pixmap)`. Without glamor, `fbDestroyPixmap()` decrements `refcnt` and frees the single `AllocatePixmap` block at `refcnt == 0`. With glamor (`dPtr->glamor`), `glamor_pixmap_private` is zero-initialized (`GLAMOR_MEMORY`, `image == NULL`, `fbo == NULL`), so `glamor_egl_destroy_pixmap() -> glamor_destroy_pixmap() -> fbDestroyPixmap()` is a clean no-op pass-through (and `0x0` DRI3-imported pixmaps already took the `width == 0` `fbCreatePixmap` path at `:906`).
  - *BACKING destroy (`dummy_driver.c:920-950, 972-984, 1032-1046`):* Unchanged. `fbCreatePixmap(pScreen, 0, 0, depth, hint)` allocates a header-only `PixmapRec` (`datasize = 0`), `ModifyPixmapHeader` points `devPrivate.ptr` at `priv->data` (grant pages), `qubes_destroy_pixmap()` calls `xf86_qubes_free_pixmap_private(priv)` only when `pixmap->refcnt == 1` (respecting the 1-biased `priv->refcount` queue for in-flight `MSG_WINDOW_DUMP_ACK`s before calling `xengntshr_unshare` + `free(priv)`), and `fbDestroyPixmap()` frees only the `0x0` `PixmapRec` block.
  - *Defense-in-depth on dump path (`xf86-input-mfndev/src/qubes.c:623-629`):* `dump_window_grant_refs()` checks `if (priv == NULL)` at `:624` *before* `xf86_qubes_pixmap_add_to_list(priv)` at `:629` and replies `wd_msg_len = 0` without leaking a list ref or sending grants.
- **Unit test exercises real driver source (`xf86-video-dummy/test/`):**
  - `driver.c:10` compiles `../src/dummy_driver.c` directly alongside `../../gui-agent/list.c`; `stubs.c` aborts on any unexpected symbol; `test-pixmap-grants.c` mirrors `AllocatePixmap`/`FreePixmap` and `xengntshr_*` and writes every byte of `devPrivate.ptr` (`height * devKind`).
  - Keeping `test/` out of `xf86-video-dummy/Makefile.am` `SUBDIRS` is safe for packaging because `SANITIZE` defaults to `-fsanitize=address,undefined` (`libasan`/`libubsan` are not RPM/Deb `BuildRequires`). (Minor note: `test-pixmap-grants.c` does not test `pixmap->refcnt > 1` or `xf86_qubes_pixmap_add_to_list`, though `qubes_destroy_pixmap` is untouched.)
- **Correction required before PR submission (commit message & `impl-gui.md:89-91`):**
  - Commit `2c9f372` lines 31-36 state: *"allocating and freeing a 13.4 MB pixmap through gntalloc costs 3.2-3.6 ms, against 0.55-1.2 ms for calloc() ... That saves about 3.5-5.2 ms per 13.4 MB frame"*.
  - `3.2-3.6 ms` vs `0.55-1.2 ms` is untouched alloc+free (difference **`2.0-3.0 ms`**); **`3.5-5.2 ms`** is the **allocate + write + free** difference (`5.5-6.7 ms` for gntalloc+write+free in `gui/evidence/gntbench.py` vs `1.5-2.0 ms` for `calloc`+write+free in `verify-gui-fable.md:122-128`, due to first-touch page faults on fresh gntalloc mappings). Quote `5.5-6.7 ms` vs `1.5-2.0 ms` (or state both rows distinctly) so the numbers subtract cleanly.

---

### 2. Daemon Commit `40c0723` (`release4.3`: `1006efb`)
**Verdict: CONFIRMED — SHIP as Draft PR (require live dom0 backpressure/restart test before ready-for-review)**

- **`BACKEND_VMM_<backend>` verified across every build path (`gui-daemon/Makefile:23-32`):**
  - `VCHAN_PKG = $(if $(BACKEND_VMM),vchan-$(BACKEND_VMM),vchan)` and `VCHAN_BACKEND = $(or $(BACKEND_VMM),xen)` add `-DBACKEND_VMM_$(VCHAN_BACKEND)` to `extra_cflags`.
  - Verified command-line and environment propagation from top-level `Makefile` into `gui-daemon/Makefile` (GNU Make propagates `MAKEOVERRIDES` and env vars across `$(MAKE) -C gui-daemon` even with `MAKEFLAGS := -rR` inside `gui-daemon/Makefile`):
    1. **RPM (`rpm_spec/gui-daemon.spec.in:146`):** `make all all-selinux BACKEND_VMM=@BACKEND_VMM@` (`qubes-builder-rpm` substitutes `xen`) -> `-DBACKEND_VMM_xen`.
    2. **Debian (`debian/rules:34`):** `make all` (`qubes-builder-debian` sets `BACKEND_VMM=xen` in `CHROOT_ENV`; standalone `dpkg-buildpackage` with `BACKEND_VMM` unset or empty evaluates `$(or ,xen)` -> `-DBACKEND_VMM_xen`, matching `debian/control:11` `libvchan-xen-dev` and `vchan.pc -> vchan-xen.pc`).
    3. **Arch (`archlinux/PKGBUILD.in:38`):** `make all BACKEND_VMM=xen LIBDIR=/usr/lib` -> `-DBACKEND_VMM_xen`.
    4. **Socket backend (`qubes-core-vchan-socket`):** `qubes-core-vchan-socket` installs only `vchan-socket.pc` (no `vchan.pc` symlink and no `libvchan_set_blocking()`), so socket builds pass `BACKEND_VMM=socket` (`make -C gui-daemon BACKEND_VMM=socket` or env `BACKEND_VMM=socket`) -> `-DBACKEND_VMM_socket`, selecting the `#else` `libvchan_buffer_space()` + `libvchan_write()` path in `gui-common/txrx-vchan.c:89-101`. Compiled with 0 warnings (`-Wall -Wextra -Werror -Werror=missing-prototypes`) against real `qubes-core-vchan-socket/vchan/libvchan.h` for `BACKEND_VMM` unset, `xen`, and `socket`. (Pre-existing: top-level `make all BACKEND_VMM=socket` stops in `shmoverride/Makefile:26`, which is Xen-only.)
    5. **GitLab CI (`.gitlab-ci.yml`):** runs Qubes Builder host/vm RPM + Deb builds above. Note `make -C gui-common check` is not wired into RPM/Deb build steps (avoiding `libasan`/`libubsan` build-dep issues in minimal chroots).
- **Closed-vchan return + queued data retention -> `restart_guid` (`gui-common/txrx-vchan.c:103-125, 150-173`):**
  - When `write_data_nonblock()` returns `< 0` and `!libvchan_is_open(vchan)`, `write_data()` returns `size` without calling `double_buffer_substract()` or `handle_vchan_error()`. Queued bytes remain in `double_buffer` (bounded by `BUFFER_SIZE_MAX = 10,000,000` in `double-buffer.c:54-70`).
  - When the main loop (`xside.c:5412-5414`) or `read_data()` (`txrx-vchan.c:140`) enters `wait_for_vchan_or_argfd_once()`, `write_data(vchan, NULL, 0)` returns `0`, `poll()` returns (immediately if peer signaled close, or within 1000 ms if domain died), and `if (!libvchan_is_open(vchan))` closes `vchan` and runs `vchan_at_eof()` = `restart_guid()` (registered at `xside.c:5385` before `get_protocol_version` / `send_xconf`), which `cleanup()`s and `execv`s `/usr/bin/qubes-guid`. Both full-ring EOF (Fable's prototype catch) and room-in-ring EOF now invoke `restart_guid` consistently.
- **Message validation & `NULL` `memcpy` fix:**
  - Inbound `read_data()`, message framing, `untrusted_*` validation in `xside.c`, and `ebuf_*` delays are unchanged. Avoiding blocking `write_data_exact` after `libvchan_buffer_space` also removes the TOCTOU window where a malicious guest mutating ring indices between `libvchan_buffer_space()` and `libvchan_write()` could stall `qubes-guid`.
  - `if (size != 0) double_buffer_append(buf, size); if (double_buffer_datacount() == 0) return size;` (`txrx-vchan.c:108-111`) fixes `write_data(vchan, NULL, 0)` -> `memcpy(dst, NULL, 0)` UB (`double-buffer.c:82`) while still flushing queued bytes when `double_buffer_datacount() > 0`.

---

### 3. Daemon Commit `4144c36` (`release4.3`: `21d4a59`)
**Verdict: CONFIRMED — SHIP as Draft PR**

- **LUT rebuild on tint change (`gui-daemon/trayicon.c:230-269, 298`):**
  - `update_tint_table(Ghandles *g)` checks `if (tint_table && tint_table_h == g->tint_h && tint_table_s == g->tint_s) return;` on every `tint_tray_and_update()` call.
  - Because `tint_table` (non-NULL) is tested first, an initial `(0.0, 0.0)` tint (black `0x000000` or gray `0x555555` label) still allocates and populates the 256 KiB table on first use. Any later change to `g->tint_h` or `g->tint_s` (via `init_tray_tint()` on `SIGHUP` reload as in PR `#187`, or direct assignment) recomputes the `mn <= mx` triangle in place without leaking memory. `calloc` failure gracefully falls back to per-pixel `rgb_to_hls()`/`hls_to_rgb()`. `g->trayicon_tint_whitehack` (`0xffffff -> 0xfefefe`) is evaluated at `:303` prior to `tint_pixel()`, so toggling it never consults the table.
  - `tint_pixel()` masks channels with `& 0xff` (`0 <= mn <= mx <= 255`), preventing any out-of-bounds table index regardless of upper bits in `XGetPixel()`.
- **Damaged-area bounds (`gui-daemon/xside.c:2558-2761`, `trayicon.c:280-318`):**
  - Sole caller is `do_shm_update()` (`xside.c:2760`). Prior to calling `tint_tray_and_update()`, `do_shm_update()` rejects negative `untrusted_{x,y,w,h}` (`:2570`), clamps to `vm_window->{width,height}` and border `image_padding` (`:2588-2670`), clamps to `vm_window->{image_width,image_height}` (`:2688-2702`, asserted `0 <= dim <= MAX_WINDOW_{WIDTH,HEIGHT}`), and enters only when `w > 0 && h > 0` (`:2755`).
  - `XCreatePixmap(..., w, h, 24)`, `put_shm_image(g, pixmap, vm_window, x, y, w, h, 0, 0)`, `XGetImage(..., pixmap, 0, 0, w, h, 0xFFFFFFFF, ZPixmap)`, `0..w-1 x 0..h-1` pixel tinting, and `XPutImage(..., vm_window->local_winid, g->context, image, 0, 0, x, y, w, h)` are all strictly in-bounds and serialize in FIFO order over the shared Xlib/XCB connection (`XGetXCBConnection`), reading untrusted shared memory once into the private pixmap as before.
- **Meaningful unit test (`gui-daemon/tests/test-trayicon.c`):**
  - Includes `../trayicon.c` directly under `gui-daemon` `extra_cflags`, enforces X11/XCB drawable & ShmPutImage/GetImage/PutImage bounds, fills new pixmaps with `0x00abcdef` sentinel garbage, verifies 2,000 random partial updates (`3,539,072` extra uploaded pixels pre-fix -> `0` post-fix), verifies dynamic tint changes (`65,536` wrong pixels on `proto/tray` -> `0` post-fix), and verifies `301,989,888` pixels (`2^24` colours x 9 labels x 2 saturation modes) + whitehack (`0` mismatches).

---

### 4. Pre/Post Unit-Test Re-Execution with Memory Cap (`prlimit --as=4294967296`)

**Note on ASan vs `RLIMIT_AS`:** All three test `Makefile`s expose `SANITIZE ?= -fsanitize=address,undefined -fno-sanitize-recover=all`. Because AddressSanitizer reserves `0xdfff0001000` (~15.4 TiB) of sparse virtual shadow memory, default ASan binaries abort at startup under `prlimit --as=4294967296` (`RLIMIT_AS` = 4 GiB virtual address space) with `ReserveShadowMemoryRange failed`. All tests were therefore re-run:
1. Under **`prlimit --as=4294967296`** with strict UBSan (`SANITIZE="-fsanitize=undefined -fno-sanitize-recover=all"`), pre-fix and post-fix, on both `main` and `release4.3`; and
2. Under **`systemd-run --user --scope -p MemoryMax=4G`** (4 GiB physical cgroup cap) with full **ASan + UBSan** (`-fsanitize=address,undefined -fno-sanitize-recover=all`).

Verbatim excerpt from the `prlimit --as=4294967296` runs on AWS (scratch worktrees removed afterward):

```text
git am on agent-main (origin/main -> perf/gui): exit=0 diff_lines=0 head_tree=8c1cc9e
git am on agent-r43 (origin/release4.3 -> perf/gui-release4.3): exit=0 diff_lines=0 head_tree=c4b8572
git am on daemon-main (origin/main -> perf/gui): exit=0 diff_lines=0 head_tree=3a8e9ff
git am on daemon-r43 (origin/release4.3 -> perf/gui-release4.3): exit=0 diff_lines=0 head_tree=c8d74a7

--- agent main-pre / r43-pre (prlimit --as=4294967296, UBSan) ---
15 check(s) failed   [exit=2]
--- agent main-post 2c9f372 / r43-post aecde15 (prlimit --as=4294967296, UBSan; + MemoryMax=4G ASan+UBSan) ---
all tests passed     [exit=0]

--- daemon vchan main-pre-strict (prlimit --as=4294967296, strict UBSan) ---
double-buffer.c:82:5: runtime error: null pointer passed as argument 2, which is declared to never be null [exit=2]
--- daemon vchan main-pre-recover / r43-pre-recover (prlimit --as=4294967296, recoverable UBSan) ---
FAIL: ring with room: no event from the agent per message: the agent sent 1000 events (1.00 per message)
FAIL: ring with room: no event from the agent per message: 3000 event requests (3.00 per message)
FAIL: agent closes the vchan, new message: vchan_at_eof is called: the daemon exited instead of returning to its main loop [exit=2]
--- daemon vchan main-post 40c0723 / r43-post 1006efb (prlimit --as=4294967296, UBSan; + MemoryMax=4G ASan+UBSan) ---
vchan model: Xen    -> all tests passed
vchan model: socket -> all tests passed  [exit=0]

--- daemon tray main-pre / r43-pre (prlimit --as=4294967296, UBSan) ---
FAIL: only the updated area is uploaded and tinted: 3539072 pixels uploaded beyond the updated areas
FAIL: only the updated area is uploaded and tinted: 2000 temporary pixmaps larger than the updated area [exit=2]
--- daemon tray proto/tray (prlimit --as=4294967296, UBSan) ---
FAIL: tint follows changed parameters: 65536 wrong pixels after tint_h and tint_s changed [exit=2]
--- daemon tray main-post 4144c36 / r43-post 21d4a59 (prlimit --as=4294967296, UBSan; + MemoryMax=4G ASan+UBSan) ---
2000 updates: 0 pixels uploaded beyond the updated areas
301989888 pixels (2^24 colours x 9 labels x 2), 0 wrong
all tests passed     [exit=0]

--- real-header daemon object builds (prlimit --as=4294967296) ---
build BACKEND_VMM=<unset> exit=0
build BACKEND_VMM=xen exit=0
build BACKEND_VMM=socket exit=0
```
