# trayicon: tint only the updated area, using a lookup table

**Draft, not live-tested.** Commit `597b89e` on `main` (`162f261` for `release4.3`; `trayicon.c` is identical on
both). Low priority: it only matters for animated tray icons.

## What it changes

For every update of a tray icon in the default `TRAY_TINT` mode, `tint_tray_and_update()` created a pixmap of the
whole icon and uploaded the whole icon into it, even if only a part changed, and then converted each pixel of the
updated area to HLS and back in double precision.

- The temporary pixmap now has the size of the updated area, and only that area is uploaded into it and read back.
- The tinted colour of a pixel depends only on its lightness, which `rgb_to_hls()` computes from the smallest and
  largest channel. A table keeps the result for every (smallest, largest) pair, computed with the same
  `rgb_to_hls()`/`hls_to_rgb()` calls, so the tinted pixels are bit for bit the same.
- The table (256 KiB) is computed when a `qubes-guid` process first tints a tray icon, and again whenever
  `tint_h`/`tint_s` differ from the values it was computed for, so a change of the label colour (for example a
  configuration reload, see #187) cannot use a stale table. If it cannot be allocated, pixels are converted one by
  one as before.
- `TRAY_BACKGROUND` mode is unchanged (it needs pixel (0,0) of the whole icon).

## Why it is safe

- Same validation: `do_shm_update()` has already clamped the area to the window and the shared image, and calls
  this only for a non-empty area, so the smaller request stays inside the shared image (the same source rectangle
  as the normal window path).
- As before, the pixels are copied once from shared memory into a private pixmap, read back and tinted there. No
  second read of qube memory and no new mapping; the read-back round trip stays.
- The output pixels are identical, so tray-icon tinting as a security indicator is unchanged.

## Evidence, with its tier

- **Microbenchmark** of a copy of the tint functions (re-run by a reviewer): about 25 → 1–2 ns per pixel, or
  55 → 2.5 µs for a 48x48 update; the table takes 0.2–0.6 ms to compute, once.
- **Unit test** (`make -C gui-daemon check`): the real `trayicon.c` against a model X server that rejects
  out-of-range ShmPutImage, GetImage and PutImage requests and fills new pixmaps with garbage; every window pixel is
  checked, including those outside the updated area.
  - 2000 random partial updates of a 48x40 icon: before, 3,539,072 pixels uploaded beyond the updated areas and
    every temporary pixmap larger than needed; after, none.
  - All 2^24 colours × 9 colours (the 8 label colours and one light colour) × reduced saturation off/on =
    301,989,888 pixels: identical to the per-pixel conversion, before and after; plus the white-pixel option.
  - Tint parameters changed through `init_tray_tint()` and by direct assignment: the result follows (a version that
    reset the table only in `init_tray_tint()` failed this check).
  - A reviewer also ran the full comparison at `-O2`, `-O2 -march=x86-64-v3` and
    `-O3 -march=x86-64-v3 -ffp-contract=fast`: 0 wrong pixels.
- **Not measured live.**

## Before leaving draft

- [ ] Run one animated tray icon in tint mode and check it visually, including after a label colour change.
