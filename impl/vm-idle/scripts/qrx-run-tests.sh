#!/bin/bash
# Run the upstream ./run-tests of a qubes-core-qrexec tree with clang ASan/UBSan
# (USE_ASAN=1) against the socket vchan built in deps/, inside a user scope with a
# memory limit (extra scope properties in QRX_SCOPE_PROPS).
# Usage: qrx-run-tests.sh TREE [pytest args]
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
tree=$1; shift
export PATH=$I/venv/bin:$PATH
export PKG_CONFIG_PATH=$I/deps/prefix/lib/pkgconfig
export USE_ASAN=1
# pandoc is not installed on this host; the man page is not needed for the tests
export PANDOC=true
cd "$tree" && exec systemd-run --user --scope --quiet -p MemoryMax=4G -p MemorySwapMax=0 ${QRX_SCOPE_PROPS-} -- xvfb-run -a ./run-tests "$@"
