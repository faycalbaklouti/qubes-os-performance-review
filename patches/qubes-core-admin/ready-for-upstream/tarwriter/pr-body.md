To build the sparse map before a backup writes a volume, `get_sparse_map()` reads all of it and compares every 512-byte block with a zero block in Python (`qubes/tarwriter.py:104-115` at cbc49fc8), also in its all-zero parts.

This checks a full, all-zero 400 KiB buffer with one comparison and skips the per-block loop. At the first block of such a buffer the loop only ends an open data block, which the new branch does too; partial buffers still go through the loop, so the sparse map and the archive do not change.

- Unit tests: `test_022_zero_buffers_not_scanned_per_block` fails on main (3200 blocks checked, not 800) and passes with the change. `test_020`/`test_021` pin the sparse map around buffer boundaries and for odd sizes (they pass on both). Full `./run-tests`, black, pylint and mypy as in CI: nothing new.
- Same output: byte-identical archives for 335 sparse files and the fedora-44-xfce template root image (20 GiB, 5.0 GiB of data). On a Qubes OS 4.3.2 test system (LVM thin): same tar stream from a qube's private volume with the stock and patched module; with the patched one installed, `qvm-backup` and `qvm-backup-restore --verify-only` pass.
- Counts: the per-block loop runs for 11.8 M instead of 41.9 M blocks of that image, and for 640 of an empty 20 GiB volume.
- Scan CPU time on a cloud VM outside Qubes (Xeon 6975P-C, Python 3.12), median (min-max) of 7 interleaved runs at two host loads: image 10.9 s (10.2-11.6) -> 6.9 s (6.5-7.3) and 8.9 s (8.3-9.6) -> 5.4 s (5.2-5.9); empty volume 10.7 s (10.0-11.2) -> 4.8 s (4.5-4.9) and 8.5 s (8.1-8.9) -> 3.9 s (3.8-4.0). Random data: no change. Worst case, every buffer zero but its last block (1 GiB, 21 runs): 0.335 s (0.324-0.362) -> 0.347 s (0.321-0.471), one extra compare per buffer. Wall time depends on the disk.

`test_022` counts the per-block loop by shadowing `range` in the module; I can drop it if you prefer only the map tests.

release4.3 has the same loop: the code hunk applies as is, the test hunk needs main's `test_013` as context; I can send a 4.3 version. #970 and #939 also touch `tarwriter.py`; `git merge-tree` shows no conflict in tarwriter files. Happy to rebase.

Written with AI assistance.
