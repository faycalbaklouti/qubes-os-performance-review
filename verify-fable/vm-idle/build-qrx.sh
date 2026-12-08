#!/bin/bash
set -ex
W=/srv/qubes-lab/runs/perf-broad-20261208/verify-fable/vm-idle/qb
R=/srv/qubes-lab/runs/perf-broad-20261208
rm -rf $W; mkdir -p $W; cd $W
git clone -q --depth 1 https://github.com/QubesOS/qubes-core-vchan-socket vs
make -C vs/vchan CFLAGS="-U_FORTIFY_SOURCE -fPIC -O1 -g" >/dev/null
make -C vs/vchan install DESTDIR=$W/inst LIBDIR=/lib INCLUDEDIR=/include >/dev/null 2>&1 || true
find $W/inst -maxdepth 3 | head -20
