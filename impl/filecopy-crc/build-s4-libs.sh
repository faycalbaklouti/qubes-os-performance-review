#!/bin/bash
# Builds the slicing-by-4 library variants for the benchmarks (upstream Makefile flags, no
# sanitizers) from the primary branch perf/filecopy-crc, and checks that the code is identical
# to the build of the reviewed commits 981cd5c/411fdc3 (bench/libs/s4): only a comment changed.
set -u
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/filecopy-crc
R=$I/qubes-linux-utils
B=$I/bench
build() { # variant crc32.c-from copy-file.c-from [perl edit of crc32.c]
    local d=$B/build-$1
    rm -rf "$d"; mkdir -p "$d"
    git -C "$R" archive perf/filecopy-crc qrexec-lib | tar -x -C "$d"
    git -C "$R" show "$2:qrexec-lib/crc32.c" > "$d/qrexec-lib/crc32.c"
    git -C "$R" show "$3:qrexec-lib/copy-file.c" > "$d/qrexec-lib/copy-file.c"
    [ -n "${4:-}" ] && perl -0pi -e "$4" "$d/qrexec-lib/crc32.c"
    (cd "$d/qrexec-lib" && env -u CFLAGS -u LDFLAGS make -s NO_REBUILD_TABLE=1 libqubes-rpc-filecopy.so.2 >/dev/null) || exit 1
    rm -rf "$B/libs/$1"; mkdir -p "$B/libs/$1"
    cp "$d/qrexec-lib/libqubes-rpc-filecopy.so.2" "$d/qrexec-lib/libqubes-pure.so.0" "$B/libs/$1/"
    echo "$1: crc32.c $(sha256sum < "$d/qrexec-lib/crc32.c" | cut -c1-12) copy-file.c $(sha256sum < "$d/qrexec-lib/copy-file.c" | cut -c1-12) $(grep -o 'char buf\[[0-9]*\]' "$d/qrexec-lib/copy-file.c") lib $(sha256sum < "$B/libs/$1/libqubes-rpc-filecopy.so.2" | cut -c1-16)"
    rm -rf "$d"
}
echo "### $(date -u +%FT%TZ) primary perf/filecopy-crc = $(git -C "$R" log --oneline -2 perf/filecopy-crc | tr '\n' ' ')"
build s4both perf/filecopy-crc perf/filecopy-crc
build s4crc perf/filecopy-crc~1 origin/main
build s4badcrc perf/filecopy-crc perf/filecopy-crc 's/return\( crc32 \^ 0xFFFFFFFF \);/return( (crc32 ^ 0xFFFFFFFF) ^ 1 );/'
for sec in .text .rodata; do
    a=$(objcopy -O binary --only-section=$sec "$B/libs/s4/libqubes-rpc-filecopy.so.2" /dev/stdout | sha256sum | cut -c1-16)
    b=$(objcopy -O binary --only-section=$sec "$B/libs/s4both/libqubes-rpc-filecopy.so.2" /dev/stdout | sha256sum | cut -c1-16)
    echo "section $sec: reviewed build (981cd5c/411fdc3) $a, primary build $b: $([ "$a" = "$b" ] && echo identical || echo DIFFERENT)"
done
