#!/bin/bash
# txrx-vchan unit test (gui-common/tests) before / after the fix, on main and release4.3,
# plus the reviewer prototype patch.
set -u
cd "$(dirname "$0")"
repo=$PWD/qubes-gui-daemon
run() { # name rev [test-only] [make args...]
    local name=$1 rev=$2 mode=${3:-}; shift 3 2>/dev/null || shift $#
    local wt=$PWD/wt-guid-$name
    rm -rf "$wt"; git -C "$repo" worktree prune
    git -C "$repo" worktree add -q --detach "$wt" "$rev"
    [ "$mode" = test-only ] && git -C "$wt" checkout -q perf/gui -- gui-common/Makefile gui-common/tests
    echo "### $name: $(git -C "$wt" log --oneline -1 | cut -c1-70)${mode:+ + test files only} $*"
    echo "### gui-common/txrx-vchan.c sha1 $(git -C "$wt" hash-object gui-common/txrx-vchan.c)"
    (cd "$wt/gui-common" && make -s check "$@" 2>&1; echo "### make check exit status: $?")
    git -C "$repo" worktree remove --force "$wt"
}
