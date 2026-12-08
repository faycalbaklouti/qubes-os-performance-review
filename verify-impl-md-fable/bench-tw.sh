#!/bin/bash
R=/srv/qubes-lab/runs/perf-broad-20261208; V=$R/verify-impl-md-fable; C=$R/impl/maintenance/qubes-core-admin
git -C $C show 0aa8b8e^:qubes/tarwriter.py > $V/tw_old.py; git -C $C show 0aa8b8e:qubes/tarwriter.py > $V/tw_new.py
truncate -s 256M $V/zero.img
cd $V && timeout 120 taskset -c 5 python3 - <<"PY"
import time, importlib
for name in ("tw_old", "tw_new"):
    m = importlib.import_module(name); best = 9
    for _ in range(3):
        with open("zero.img", "rb") as f:
            t = time.process_time(); r = list(m.get_sparse_map(f)); best = min(best, time.process_time() - t)
    print("RESULT %s 256MiB zero: %.3f s CPU map=%s" % (name, best, r))
PY
rm -f $V/tw_old.py $V/tw_new.py $V/zero.img; rm -rf $V/__pycache__
