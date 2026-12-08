#!/bin/bash
# Pre-fix / post-fix run of the dummyqbs pixmap test, on main and release4.3.
set -u
cd "$(dirname "$0")"
SDK=$(cd sdk/root && pwd)
export XORG_SERVER_CFLAGS="-I$SDK/usr/include/xorg -I$SDK/usr/include -I/usr/include/pixman-1 -fvisibility=hidden"
repo=$PWD/qubes-gui-agent-linux
run() { # name base-commit [test-only]
    local wt=$PWD/wt-agent-$1
    rm -rf "$wt"; git -C "$repo" worktree prune
    git -C "$repo" worktree add -q --detach "$wt" "$2"
    if [ "${3:-}" = test-only ]; then
        git -C "$wt" checkout -q perf/gui -- xf86-video-dummy/test xf86-video-dummy/.gitignore
    fi
    echo "### $1: $(git -C "$wt" log --oneline -1 | cut -c1-60)${3:+ + test files only}"
    echo "### dummy_driver.c sha1 $(git -C "$wt" hash-object xf86-video-dummy/src/dummy_driver.c)"
    (cd "$wt/xf86-video-dummy/test" && make -s check 2>&1; echo "### make check exit status: $?")
    git -C "$repo" worktree remove --force "$wt"
}
run main-prefix origin/main test-only
run main-postfix perf/gui
run release4.3-prefix origin/release4.3 test-only
run release4.3-postfix perf/gui-release4.3
