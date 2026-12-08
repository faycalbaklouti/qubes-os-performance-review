#!/bin/bash
# trayicon unit test (gui-daemon/tests) before / after the fix, plus the reviewer prototype.
# Runs under a 4 GiB memory cap (systemd-run --user --scope).
set -u
cd "$(dirname "$0")"
repo=$PWD/qubes-gui-daemon
export PKG_CONFIG_PATH=$PWD/sdk/pkgconfig
inc=$(cd ../../src/qubes-gui-common/include && pwd)
run() { # name rev [test-only]
    local name=$1 rev=$2 mode=${3:-}
    local wt=$PWD/wt-tray-$name
    rm -rf "$wt"; git -C "$repo" worktree prune
    git -C "$repo" worktree add -q --detach "$wt" "$rev"
    [ "$mode" = test-only ] && git -C "$wt" checkout -q perf/gui -- gui-daemon/Makefile gui-daemon/tests
    echo "### $name: $(git -C "$wt" log --oneline -1 | cut -c1-70)${mode:+ + test files only}"
    echo "### gui-daemon/trayicon.c sha1 $(git -C "$wt" hash-object gui-daemon/trayicon.c)"
    (cd "$wt/gui-daemon" && systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 -- make -s check CFLAGS="-I$inc" 2>&1; echo "### make check exit status: $?")
    git -C "$repo" worktree remove --force "$wt"
}
