# dummyqbs: grant-share only window backing pixmaps

**Draft.** Commit `f826b47` on `main` (`2166b2f` for `release4.3`; the changed file is identical on both).
Not yet tested in a real GUI session with this exact commit; see "Before leaving draft".

## What it changes

`qubes_create_pixmap()` backs every pixmap with a non-zero size by grant pages shared with the GUI domain. For each
pixmap, gntalloc allocates and zeroes pages, grants them, and Xorg maps them; destroying the pixmap unmaps them
(with a TLB shootdown), revokes and frees them.

Only window contents are ever sent to the GUI daemon. `dump_window_grant_refs()` (xf86-input-mfndev) sends the
grants of the window pixmap of a realized top-level window. The agent redirects all top-level windows, so that
pixmap is a composite backing pixmap, created with `CREATE_PIXMAP_USAGE_BACKING_PIXMAP` (`compNewPixmap()` is the
only user of that hint in xorg-server 21.1). Otherwise it is the screen pixmap, which has no grants since #233.
Glyph pictures, scratch pixmaps and all client pixmaps never leave the X server, yet pay the full grant cost.
GTK3 (through cairo-xlib) paints every frame into a new pixmap the size of the repainted area, so each frame pays it.

This change allocates every pixmap other than a composite backing pixmap with `fbCreatePixmap()`, as zero-sized
pixmaps already are. Window pixmaps are allocated exactly as before.

## Why it is safe

- Qube-side only. dom0 and `qubes-guid` are unchanged and validate everything as before.
- The pixmaps whose grants can reach the GUI daemon are allocated as before; all others are no longer granted, so
  the GUI domain (dom0 or sys-gui) can map fewer of the qube's pages.
- Non-window pixmaps are still zero-filled: `fbCreatePixmap()` uses `AllocatePixmap()`, which uses `calloc()`.
- If a pixmap without grants ever reached `dump_window_grant_refs()`, it would be refused before any reference is
  taken, as the screen pixmap is today ("can't dump window without grant table allocation"); the agent then sends
  nothing for that window.
- The destroy path already handled pixmaps without grants (size 0, screen pixmap).

## Measurements, with their evidence tier

1. **Real hardware, read-only `/proc`**, one disposable qube (Fedora 44, gui-agent 4.3.21) whose terminal
   applications repainted a 2560x1385 window all day. This is a heavy workload, not a typical desktop.
   - Xorg's gntalloc file offset, which only grows, showed 100.6 TB allocated in 8.3 days (140 MB/s on average).
   - 32 % of Xorg's CPU time was kernel time. Over 74 samples it followed the gntalloc churn
     (kernel % = 0.43 + 0.041 × MB/s, R² = 0.96).
   - This is a correlation. There is **no A/B comparison on real hardware**.
2. **Microbenchmark on the same machine**, one 13.4 MB pixmap:
   - allocate and free: 3.2–3.6 ms through gntalloc, 0.55–1.2 ms with `calloc()` (difference 2.0–3.0 ms);
   - allocate, write once and free: 5.5–6.7 ms through gntalloc, 1.5–2.0 ms with `calloc()` (difference
     3.5–5.2 ms per 13.4 MB frame).
   - A first comparison against `malloc()` instead of `calloc()` overstated the saving.
3. **Nested test lab** (Xen inside KVM): **lab only, relative numbers**.
   - Reviewer's run with a prototype of this change (same code, different comment): Xorg CPU 4.4 % → 2.5 %, kernel
     time −94 %, gntalloc churn 55 MB/s → 0, live grant mappings 71 → 1. A terminal window rendered by that
     prototype was displayed in dom0 through the normal agent and GUI daemon path.
   - Re-run with a build whose preprocessed `dummy_driver.c` is token-identical to this commit: private Xorg `:1`
     with composite redirection, a 120x40 terminal redrawn 4 times per second, two 40 s runs per driver.
     Xorg CPU 2.45 % → 1.45 % (−41 %), kernel time 0.85 % → 0.1 % (−88 %; 0.1 % is 4 clock ticks in 40 s),
     context switches −24 %, gntalloc churn 31 MB/s → 0, grant mappings 71 → 1. The terminal used the same CPU
     in both cases.
   - Window kinds on the same private Xorg, inside the qube only (no agent, no dom0): a normal window (resized,
     unmapped and mapped again, with a client pixmap copied in), an ARGB window, an override-redirect window and a
     shaped window each still got one grant-backed backing pixmap, with the same contents as with the stock driver.
   - **With this exact commit, the display in dom0 and tray icons were never observed.**

## Tests in this PR

`make -C xf86-video-dummy/test check` (needs the xorg-server SDK headers; sanitizers by default, `SANITIZE=` to
disable). The test builds the real `dummy_driver.c` against stubs of the X server and libxengnttab; `stubs.c`
aborts on any X server function outside the pixmap code.

- The test installs the `CreatePixmap`/`DestroyPixmap` hooks itself, the same way `DUMMYScreenInit()` does;
  screen initialisation itself is not run or tested.
- The xf86-qubes-common private is stored in the stub pixmap instead of the real dix private mechanism.
- It checks which usage hints get grant pages (only `CREATE_PIXMAP_USAGE_BACKING_PIXMAP`, and never size 0), that a
  backing pixmap lives in exactly `ceil(stride × height / 4096)` granted pages, that every pixmap has pixel memory
  of the right size (all of it written under AddressSanitizer), that `DestroyPixmap` releases grant pages exactly
  once, and the grant-allocation failure path.
- Upstream fails 15 checks (client, client bitmap, scratch, glyph and shared pixmaps get grant pages); with this
  change all pass, on `main` and `release4.3`.
- The test is not run by the package build or CI. It was built against Ubuntu 24.04 xorg-server 21.1.12 SDK
  headers (Fedora 44 has 21.1.26). With the same headers, the driver builds with the repository's autotools build
  and `CFLAGS="-O2 -g -Wall -Werror"` with no warnings, and its undefined symbols are unchanged.

## Related

- #277 (follow GUI domain changes) changes the same function and will need a rebase; with this change it has far
  fewer pixmaps to re-share.

## Before leaving draft

- [ ] Build the driver from this commit and run one real GUI session with it: windows displayed in dom0, a tray
      icon, an ARGB window, override-redirect menus, window resizing.
- [ ] Run the openQA GUI tests.
- [ ] Only if a speed-up is to be claimed: an A/B comparison on real hardware.
