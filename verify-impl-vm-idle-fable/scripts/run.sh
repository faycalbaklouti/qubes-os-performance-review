#!/bin/bash
# usage: run.sh TREE [pytest args]; builds with clang ASan/UBSan against the socket vchan (implementer deps, read-only)
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
export PATH=$I/venv/bin:$PATH PKG_CONFIG_PATH=$I/deps/prefix/lib/pkgconfig USE_ASAN=1 PANDOC=true PYTHONDONTWRITEBYTECODE=1
t=$1; shift
cd /srv/qubes-lab/runs/perf-broad-20261208/verify-impl-vm-idle-fable/trees/$t && exec xvfb-run -a ./run-tests -p no:cacheprovider "$@"
