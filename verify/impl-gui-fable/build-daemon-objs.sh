#!/bin/bash
# Compile gui-common/txrx-vchan.c and gui-daemon/trayicon.c with the gui-daemon Makefile rules
# (-Wall -Wextra -Werror ...) against the real libvchan.h of the Xen and of the socket backend.
# Usage: build-daemon-objs.sh <rev>...   (compile only; no libvchan/libqubes-pure to link here)
cd "$(dirname "$0")"
export PKG_CONFIG_PATH=$PWD/sdk/pkgconfig
for rev in "$@"; do
    d=$PWD/scratch/guid-${rev//\//-}
    rm -rf "$d"; mkdir -p "$d"
    git -C qubes-gui-daemon archive "$rev" gui-common gui-daemon include | tar -x -C "$d"
    for b in "" xen socket; do
        rm -f "$d"/gui-common/*.o "$d"/gui-daemon/*.o
        out=$(make -C "$d/gui-daemon" ${b:+BACKEND_VMM=$b} CFLAGS="-I$PWD/../../src/qubes-gui-common/include" \
            ../gui-common/txrx-vchan.o ../gui-common/double-buffer.o trayicon.o 2>&1)
        st=$?
        echo "### $rev ($(git -C qubes-gui-daemon rev-parse --short "$rev")) BACKEND_VMM=${b:-<unset>}: exit $st, defines: $(echo "$out" | grep -o "\-DBACKEND_VMM_[a-z]*" | sort -u | tr "\n" " ")"
        [ $st = 0 ] || echo "$out" | grep -E "error|warning" | head -3
    done
done
