#!/bin/bash
# Pre-fix / post-fix runs of the new tests, commit by commit: the test files of
# commit C are run against the code of its parent (pre) and of C (post).
set -u
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/dom0-desktop
QREXEC=$I/../../src/qubes-core-qrexec
W=$I/wt-prepost
run_dlm() {  # commit tests...
    local commit=$1; shift
    local parent; parent=$(git -C $I/qubes-desktop-linux-manager rev-parse --short "$commit^")
    for code in "$parent" "$commit"; do
        rm -rf $W; git -C $I/qubes-desktop-linux-manager worktree prune
        git -C $I/qubes-desktop-linux-manager worktree add -q --detach $W "$code"
        git -C $W checkout -q "$commit" -- qui/tests
        echo "### desktop-linux-manager: tests of $commit, code of $code ($( [ $code = $parent ] && echo PRE-FIX || echo POST-FIX))"
        (cd $W && PYTHONPATH=$W:$I/qubes-core-admin-client:$QREXEC:$I/pydeps \
            timeout 600 xvfb-run -a python3 -m pytest -p no:cacheprovider -q -rA "$@" 2>&1 \
            | grep -E '^(PASSED|FAILED|ERROR) |^E  |^[0-9]+ (passed|failed)|[0-9]+ (passed|failed)' | grep -v "^PASSED qui/tests/test_domains.py::test_(gui|change|disconnect)" | cut -c1-220 | head -14)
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
        (cd $W && PYTHONPATH=$W/test-packages:$W timeout 600 python3 -m pytest -p no:cacheprovider -q -s -rA "$@" 2>&1 \
            | grep -E '^(PASSED|FAILED|ERROR) |^E  |[0-9]+ (passed|failed)' | grep -v "^PASSED qui/tests/test_domains.py::test_(gui|change|disconnect)" | cut -c1-220 | head -14)
    done
}
run_dlm be7b8c3 qui/tests/test_disk_space.py
run_dlm 9ee965d qui/tests/test_disk_space.py
run_dlm 771b68a qui/tests/test_disk_space.py
run_dlm 4aef464 qui/tests/test_domains.py
run_cac 1e5b4b3 qubesadmin/tests/app.py -k "test_013_refresh or test_014_refresh"
rm -rf $W; git -C $I/qubes-desktop-linux-manager worktree prune; git -C $I/qubes-core-admin-client worktree prune
