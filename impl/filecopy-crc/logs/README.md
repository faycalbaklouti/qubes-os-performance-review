# Logs of impl/filecopy-crc

Decision (2026-12-08): the deliverable is the **slicing-by-4** series (branch `perf/filecopy-crc`,
`0a71422` + `44ef406`; patches `patches/qubes-linux-utils/filecopy-crc-PRIMARY-slice4-*`).
The slicing-by-8 series is a **rejected** alternative (branch `perf/filecopy-crc-slice8-rejected`,
`b441e14` + `acc5175`; patches `filecopy-crc-REJECTED-slice8-*`). Reviewed states are tagged
`reviewed-slice4` (`411fdc3`), `reviewed-slice8` (`f83ee6f`), `reviewed-slice8-release4.3` (`105dde7`).

## Primary (slicing-by-4 + 64 KiB buffer)

| file | what |
|---|---|
| `s4-tests-summary.txt`, `s4-tests-*.txt`, `s4-mutant-*.diff` | pre-fix / post-fix unit tests (gcc, clang, ASan+UBSan), `make check`, 7 mutants, `-m32` compile (`run-tests-s4.sh`) |
| `s4-tests-m32-compile.txt` | ILP32 compile check of `crc32.c` |
| `s4-release43.txt` | primary patches applied with `git am` to `release4.3`, `make check` with ASan+UBSan |
| `s4-ci-coverage-check.txt` | `make check` with the GitLab CI flags, gcov of `crc32.c` and `copy-file.c` |
| `s4-abi-check.txt` | exported symbols, `NEEDED`, `.text`/`.rodata` sizes against upstream |
| `build-s4-libs.txt` | benchmark builds of the primary; `.text`/`.rodata` identical to the reviewed `981cd5c`/`411fdc3` build |
| `realhw-s4-bench.txt` | real hardware (this qube): CRC differential and speed against the installed 4.3.19 library, endpoints for installed / upstream / commit 1 / both commits, mixed ends, negative control (`bench-local-s4.sh`) |
| `alt-slice4-aws.txt` | AWS host: `make check` with sanitizers, 4 GiB differential against upstream, endpoints, mixed ends (`test-alt-s4.sh`; same code as the primary) |
| `live-lab-s4.txt`, `live-lab-s4-qcow2.txt` | live qrexec in the lab, both directions, negative controls (`live-dom0-s4.sh`) |
| `crcvariants-aws.txt`, `crcvariants-realhw.txt` | checksum alone: byte loop, slicing-by-4/8/16, zlib |
| `footprint-model.txt` | standalone cache-footprint model (`footprint-model.py`) |
| `exports.txt` | sha256 of the exported patch files |

## Rejected slicing-by-8 series (kept for the record; file names as cited by the verifiers)

`tests-summary.txt`, `tests-*.txt`, `mutant-*.diff`, `release43.txt`, `abi-check.txt`,
`tests-final-ci-coverage-check.txt`, `bench-aws-build.txt`, `bench-aws-run.out`, `crcdiff-aws.txt`,
`fcpair-aws.txt`, `interop-aws.txt`, `realhw-bench.txt`, `live-lab.txt`.
