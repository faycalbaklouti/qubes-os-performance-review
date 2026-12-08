#!/bin/bash
# Pre-fix / post-fix runs of the new tests on the rebased branch: the test files of
# commit C are run against the code of PRE (default: the parent of C) and of C.
# Every pytest run is confined with systemd-run (MemoryMax=4G, no swap).
set -u
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/dom0-desktop
QREXEC=$I/../../src/qubes-core-qrexec
W=$I/wt-prepost
LIMIT="systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 --"
run_dlm() {  # commit pre-code tests...
    local commit=$1 pre=$2; shift 2
    [ "$pre" = parent ] && pre=$(git -C $I/qubes-desktop-linux-manager rev-parse --short "$commit^")
    for code in "$pre" "$commit"; do
        rm -rf $W; git -C $I/qubes-desktop-linux-manager worktree prune
        git -C $I/qubes-desktop-linux-manager worktree add -q --detach $W "$code"
        git -C $W checkout -q "$commit" -- qui/tests
        echo "### desktop-linux-manager: tests of $commit, code of $code ($( [ $code = $pre ] && echo PRE-FIX || echo POST-FIX))"
        (cd $W && $LIMIT env PYTHONPATH=$W:$I/qubes-core-admin-client:$QREXEC:$I/pydeps \
            timeout 600 xvfb-run -a python3 -m pytest -p no:cacheprovider -q -rfE "$@" 2>&1 \
            | grep -E '^E  |^FAILED|^ERROR|[0-9]+ (passed|failed)' | cut -c1-200 | head -8)
    done
}
run_cac() {  # commit tests...
    local commit=$1; shift
    local parent; parent=$(git -C $I/qubes-core-admin-client rev-parse --short "$commit^")
    for code in "$parent" "$commit"; do
        rm -rf $W; git -C $I/qubes-core-admin-client worktree prune
        git -C $I/qubes-core-admin-client worktree add -q --detach $W "$code"
        git -C $W checkout -q "$commit" -- qubesadmin/tests
        echo "### core-admin-client: tests of $commit, code of $code ($( [ $code = $parent ] && echo PRE-FIX || echo POST-FIX))"
        (cd $W && $LIMIT env PYTHONPATH=$W/test-packages:$W timeout 600 python3 -m pytest -p no:cacheprovider -q -s -rfE "$@" 2>&1 \
            | grep -E '^E  |^FAILED|^ERROR|[0-9]+ (passed|failed)' | cut -c1-200 | head -8)
    done
}
run_dlm 9bc9ff0 parent qui/tests/test_disk_space.py
run_dlm cec2e4e parent qui/tests/test_disk_space.py
run_dlm 4d94852 parent qui/tests/test_disk_space.py
run_dlm f5d9bc9 parent qui/tests/test_domains.py
run_dlm f5d9bc9 824ce7e qui/tests/test_domains.py
run_cac 1e5b4b3 qubesadmin/tests/app.py -k "test_013_refresh or test_014_refresh"
rm -rf $W; git -C $I/qubes-desktop-linux-manager worktree prune; git -C $I/qubes-core-admin-client worktree prune
