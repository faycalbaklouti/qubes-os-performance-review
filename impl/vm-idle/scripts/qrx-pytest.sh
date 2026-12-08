#!/bin/bash
# Run pytest on an already built qubes-core-qrexec tree (no rebuild), with the
# environment of ./run-tests USE_ASAN=1, inside a user scope with a memory limit
# (extra scope properties, e.g. "-p CPUQuota=100%", in QRX_SCOPE_PROPS).
# Usage: qrx-pytest.sh TREE [pytest args]
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
tree=$1; shift
export PATH=$I/venv/bin:$PATH
export ASAN_OPTIONS=leak_check_at_exit=0
# QRX_COVERAGE=1: run pytest under coverage, exactly like ./run-tests does
if [ -n "${QRX_COVERAGE-}" ]; then run=(python3 -m coverage run -m pytest); else run=(python3 -m pytest); fi
cd "$tree" && exec systemd-run --user --scope --quiet -p MemoryMax=4G -p MemorySwapMax=0 ${QRX_SCOPE_PROPS-} -- "${run[@]}" -p no:cacheprovider -o "python_files=*.py" "$@"
