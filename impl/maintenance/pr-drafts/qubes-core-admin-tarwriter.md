# tarwriter: check a whole zero buffer at once when building the sparse map

Draft PR for QubesOS/qubes-core-admin, branch `perf/maintenance`, 1 commit (`0aa8b8e75026`), based on
`main` `73933dd1f5c4`.

## What is wrong

Backup writes block devices (LVM volumes) with `qubes.tarwriter`. Before any data is written,
`get_sparse_map()` scans the whole volume and compares each 512-byte block with a zero block in
Python: 800 slices and comparisons per 400 KiB buffer, also in the large unused parts of a volume.

## What this changes

If a full buffer is all zero (one C-level comparison), it ends an open data block at the start of
the buffer, which is exactly what the per-block loop does at the first block of such a buffer, and
skips the per-block loop. Partial buffers (the end of the file) still go through the per-block loop,
so even the handling of a last, partial block is unchanged. 9 added lines.

The sparse map, and so the archive, stay byte-identical. The volume data is only compared with
zeros, as before.

## Tests (unit tests)

- `test_020_sparse_map_buffer_boundaries`: exact sparse maps for data and holes around the 400 KiB
  buffer boundaries and an odd-size zero tail; the archive extracts with GNU tar to identical
  content with the same allocated blocks.
- `test_021_sparse_map_odd_size`: exact maps for odd file sizes, including a zero tail that the
  current code keeps as data.
- `test_022_sparse_map_zero_buffers`: for a file with three all-zero buffers and one buffer with
  data, only the data buffer's 800 blocks may be checked one by one.
- Without the code change: `test_020` and `test_021` pass (they pin the current output) and
  `test_022` fails with `3200 != 800`. With it: `qubes.tests.tarwriter` 15 OK;
  `qubes.tests.backup` + `qubes.tests.tarwriter` 21 OK.

`test_022` counts the checked blocks by patching the name `range` in the `qubes.tarwriter` module, so
it depends on how the loop is written. If you prefer another form, I can:

- move the per-block loop into a small helper and count its calls with
  `mock.patch.object(qubes.tarwriter, "<helper>", wraps=...)`, or
- drop `test_022`, keep `test_020`/`test_021` to pin the output, and leave the speed-up to the
  numbers below.

## Byte-identical output (offline comparison, not part of the PR)

The old and new `get_sparse_map()` were compared on 400 random files (277 of them with at least one
all-zero buffer), with odd sizes and data or zero runs of 1 byte to 800 KiB around buffer
boundaries. The sparse maps and the complete archives written by `main()` (with `os.getpid` fixed,
because the PID is part of the member name) were identical in all cases.

## Measurements (microbenchmark only)

One core of an Intel Xeon 6975P-C, CPU time of `get_sparse_map()`, best of 3:

| Input | Before | After |
|---|---|---|
| 256 MiB, all zero | 0.072 s | 0.030 s |
| 256 MiB, 32 data extents | 0.075 s | 0.035 s |
| 64 MiB random data (no zero buffer) | 0.015 s | 0.015 s |

A second run on a busy machine gave 0.109 s -> 0.033 s for the 256 MiB zero file. The impact on a
backup is small: a few seconds per large, mostly empty volume. Not measured in a real backup.

## Notes

- `release4.3`: the code applies unchanged. The test hunk needs another anchor, because release4.3
  has no `test_013_compress_program_failed`. With the same tests placed there: 14 OK, and
  `test_022` fails (`3200 != 800`) without the code change.
