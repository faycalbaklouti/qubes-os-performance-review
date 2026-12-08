#!/bin/bash
# Build dummyqbs_drv.so with the repository build system (autotools) and -Wall -Werror,
# against Ubuntu 24.04 xorg-server 21.1.12 SDK headers extracted to sdk/root (not installed).
set -eu
cd "$(dirname "$0")"
SDK=$PWD/sdk/root
export PKG_CONFIG_PATH=$PWD/sdk/pkgconfig ACLOCAL_PATH=$SDK/usr/share/aclocal
for rev in "$@"; do
    d=$PWD/scratch/drv-${rev//\//-}
    rm -rf "$d"; mkdir -p "$d"
    git -C qubes-gui-agent-linux archive "$rev" xf86-video-dummy xf86-qubes-common include gui-agent/list.c | tar -x -C "$d"
    echo "### $rev ($(git -C qubes-gui-agent-linux rev-parse --short "$rev"))"
    make -s -C "$d/xf86-qubes-common" CFLAGS="-O2 -g -Werror" libxf86-qubes-common.so
    (cd "$d/xf86-video-dummy" && ./autogen.sh --quiet >"$d/autogen.log" 2>&1) || { tail -5 "$d/autogen.log"; exit 1; }
    make -C "$d/xf86-video-dummy" V=1 CFLAGS="-O2 -g -Wall -Werror" >"$d/make.log" 2>&1 || { grep -E "error|warning" "$d/make.log" | head; exit 1; }
    grep -c "Werror" "$d/make.log" | sed "s/^/compile+link lines with -Werror: /"
    echo "warnings: $(grep -c "warning:" "$d/make.log" || true)"
    so=$d/xf86-video-dummy/src/.libs/dummyqbs_drv.so
    echo "sha256 $(sha256sum "$so" | cut -c1-16)  undefined symbols: $(nm -D --undefined-only "$so" | wc -l)"
    nm -D --undefined-only "$so" | awk "{print \$2}" | sort > "$d/undef.txt"
done
