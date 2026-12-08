#!/bin/bash
# Round 4: does the TC_40 run_timers() guard turn the "no try later" mutant's endless, growing
# test run into a fast failure?  Every run is inside a memory-limited user scope.
# usage: guard_check.sh <code-ref> <old-test-file> <new-test-file> <results-file>
set -u
REPO=/srv/qubes-lab/runs/perf-broad-20261208/qmemman-fix/qubes-core-admin
D=${QMM_SCRATCH:-/dev/shm/qmm4}
ref=$1 old=$2 new=$3 out=$4

tree() {  # tree <mutant:0|1> <test file>
    rm -rf $D/g && mkdir -p $D/g && git -C $REPO archive $ref qubes | tar -x -C $D/g
    cp "$2" $D/g/qubes/tests/qmemman.py
    [ "$1" = 1 ] && python3 - $D/g/qubes/tools/qmemmand.py <<'EOF'
import sys
p = sys.argv[1]
s = open(p).read()
old = """            # try later, unless the balance below runs
            system_state.deferred_balance_time = (
                time.monotonic()
                + qubes.qmemman.systemstate.MIN_SURPLUS_BALANCE_INTERVAL_S
            )
"""
assert s.count(old) == 1
open(p, "w").write(s.replace(old, ""))
EOF
    return 0
}

run() {  # run <label> <MemoryMax> <timeout s>
    local t0 t1 rc
    t0=$(date +%s.%N)
    (cd $D/g && systemd-run --user --scope -q -p MemoryMax=$2 -p MemorySwapMax=0 -- \
        timeout $3 env PYTHONPATH=. python3 -m pytest -p no:cacheprovider -q --tb=line -rf \
        qubes/tests/qmemman.py > $D/g.out 2>&1)
    rc=$?
    t1=$(date +%s.%N)
    printf '%-44s exit %3d after %6.1f s | %s\n' "$1" $rc "$(python3 -c "print(round($t1 - $t0, 1))")" \
        "$(grep -E "^FAILED|passed|failed|Killed" $D/g.out | sed 's/^FAILED qubes.tests.qmemman.py:://' | tr '\n' ' ' | cut -c1-260)"
}

{
    echo "code $ref ($(git -C $REPO rev-parse --short $ref)); scope MemoryMax as given, MemorySwapMax=0"
    tree 0 "$old"; run "real code, old test file (512M)" 512M 120
    tree 0 "$new"; run "real code, guarded test file (512M)" 512M 120
    tree 1 "$old"; run "mutant (no 'try later'), old test file (512M)" 512M 120
    tree 1 "$new"; run "mutant (no 'try later'), guarded test file (512M)" 512M 120
} | tee -a "$out"
rm -rf $D/g $D/g.out
