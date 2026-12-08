# qvm-template: don't gzip the template payload only to unpack it again

Draft PR for QubesOS/qubes-core-admin-client, branch `perf/maintenance`, 1 commit
(`93840cc60df0`), based on `main` `9bd168a0688e`.

## What is wrong

`rpm2archive` writes a gzip-compressed archive unless it is given `-n`. Both template pipelines
decompress that archive right away with `tar`'s `z` flag:

- `extract_rpm()` in `qvm-template` (install, reinstall, upgrade, downgrade; the GUI template
  manager uses the same code);
- `import_root_img()` in `qvm-template-postprocess`.

Both read the whole template payload (about 5.9 GB for fedora-44-xfce). So every install compresses
and decompresses the payload twice, and the single-threaded gzip compression is the slowest step of
both pipelines.

## What this changes

- `-n` for both `rpm2archive` calls, and no `z` for both `tar` calls. The two edits only work
  together: `rpm2archive -n - | tar xz` fails with "not in gzip format".
- `Requires: rpm >= 4.17`, the first rpm version with `-n`. R4.3 dom0 has rpm 4.20, R4.2 dom0 has
  4.18.

## What does not change

- The package is verified with `rpmkeys --checksig` (signature and digests) before it is extracted,
  for downloaded, cached and local packages. That code is not touched.
- `rpm2archive` does not check the payload digests itself, with or without `-n`. Tested with rpm
  4.18.2 by changing one payload byte at three different offsets:
  - at two offsets, both `rpm2archive -` and `rpm2archive -n -` exited 0 with different content;
  - at the third, both failed because zstd could not decode the payload;
  - `rpmkeys --checksig` reported `DIGESTS NOT OK`.

  So, as today, the check before extraction is what protects this step.
- `tar` reads the same archive members and applies the same filters (`--exclude`, `--wildcards`).

## Tests (unit tests, run on Ubuntu 24.04 with rpm 4.18.2 and GNU tar 1.35)

- Updated the expected command lines in `test_010_extract_rpm_success` and
  `test_011_extract_rpm_fail`.
- New `test_012_extract_rpm_uncompressed` (mocked `Popen`): `rpm2archive` gets `-n`, and the tar
  mode has no `z`.
- New `test_003_import_root_img_tar_uncompressed` (real tools): builds a real RPM with `rpmbuild`,
  as `test_001_import_root_img_tar` does, and runs `import_root_img()` through a wrapper around the
  real `rpm2archive`. It checks that tar gets a plain tar stream (not gzip) and that the imported
  data is unchanged.
- Without the code change: 7 failures (`test_010`, the 4 subtests of `test_011`, the 2 new tests).
  With it: `qubesadmin.tests.tools.qvm_template` + `qvm_template_postprocess`, 145 tests OK
  (2 skipped because `rpmcanon` is not installed on the test machine, as without the change).

## Measurements (microbenchmark only, not a template install)

One core of an Intel Xeon 6975P-C. The input is a synthetic RPM with the template layout:
root.img of 224 MiB with 160 MiB of real library data, split into 64 MiB parts, zstd payload,
167 MB uncompressed archive. I ran the real `extract_rpm()` and the exact `import_root_img()`
pipeline commands:

| Step | Before | After |
|---|---|---|
| `extract_rpm()` | 6.72 s | 0.37 s |
| import pipeline | 6.84 s | 0.51 s |

The extracted files and the sha256 of the rebuilt root.img are identical before and after.

**End-to-end install time was not measured.** A real install also downloads the template and writes
its root volume (about 6 GiB for fedora-44-xfce). The saving is the pipeline CPU time. Scaled from
the numbers above, it is several minutes per template install on a CPU like this one (an estimate,
not a measurement).

Also checked read-only on a nested Qubes 4.3.2 test system (dom0 rpm 4.20.1, tar 1.35):
`rpm2archive --help` lists `-n`. For a real RPM, `rpm2archive - | tar tvzf -` and
`rpm2archive -n - | tar tvf -` list the same members, and extraction with the same filters gives the
same tree.

## Notes

- `release4.3`: the commit applies cleanly; the touched test modules pass there (136 OK).
- The open PR "Disentangle reusable template logic from qvm-template CLI" touches the same file.
- The Debian and Arch packaging do not declare `rpm2archive` today; this PR does not change that.
