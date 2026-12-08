# vm-idle bench artifacts (reproduction)

- `bench.c` + `parse_orig.inc`: per-tick cost of meminfo-writer (exact upstream parse()).
  `gcc -Wall -Wextra -Werror -O2 -static -o bench bench.c && ./bench 20000`
- `variants/*/meminfo-writer.c`: r43-v4.3.19 (upstream tag), r43-adaptive (patched), upstream-main
  (qubes-linux-utils caf6beb0f4a5), swapfix (main + swapinfo fix), swapfix-adaptive (main + both patches).
- `sim/sim.c`, `sim/run_tests.sh`: deterministic virtual-time harness that compiles each unmodified
  meminfo-writer.c with only open/pread/usleep/fork/xs_* redirected. `sim/run_tests.sh` -> `sim-results.txt`.
  Built with ASan/UBSan; `-fno-sanitize=alignment` only because of the pre-existing upstream
  misaligned type-punned load at meminfo-writer.c:49 (untouched by the patches).
- `mw/`, `r43/`, `qrexec/`: git repos with upstream baseline + patch commits; `patches-out*/` = format-patch output
  (copied to ../../patches/vm-idle-*.patch).
- qrexec-agent tests: rsync src/qubes-core-qrexec (no .git) to two trees, copy `qrexec/qrexec-agent.c` into one,
  build vchan-socket (github.com/QubesOS/qubes-core-vchan-socket e1da6da, needs CFLAGS+=-U_FORTIFY_SOURCE on Ubuntu)
  into a local prefix, build libqrexec/agent/daemon with BACKEND_VMM=socket, CC=clang,
  CFLAGS=-fsanitize=address,undefined and -Wl,-rpath to the prefix; then
  `PYTHONPATH=<psutil dir> ASAN_OPTIONS=leak_check_at_exit=0 python3 -m pytest -o python_files=*.py qrexec/tests/socket/agent.py`
  and `qrexec/tests/socket/test_idle_wakeups.py` (copy of `qrexec/test_idle_wakeups.py`).
  Results: `qrexec-tests-orig.txt`, `qrexec-tests-patched.txt` (73 passed / 5 failed in BOTH; same 5 stream tests).
  Idle test: upstream 6 context switches in 6 s (FAIL), patched 0 (PASS).
- `evidence-realhw-and-lab.txt`: verbatim real-hardware and lab observations used in notes/vm-idle.md.
