#!/bin/bash
# AWS host (KVM guest, not the nested lab): build the library variants without sanitizers
# (upstream Makefile flags), then
#  1. crcdiff: old vs new Crc32_ComputeBuf side by side, incl. a >4 GiB chained stream
#  2. fcpair: packer and unpacker of the library in two processes, 1 GiB random file in
#     /dev/shm, every variant, interleaved; mixed old/new ends; negative controls
set -u
ulimit -c 0
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/filecopy-crc
R=$I/qubes-linux-utils
B=$I/bench
L=$I/logs
D=/dev/shm/filecopy-crc-bench
mkdir -p "$B/libs" "$L"

build() { # variant crc32.c-from copy-file.c-from [perl edit of crc32.c]
    local d=$B/build-$1
    rm -rf "$d"; mkdir -p "$d"
    git -C "$R" archive HEAD qrexec-lib | tar -x -C "$d"
    git -C "$R" show "$2:qrexec-lib/crc32.c" > "$d/qrexec-lib/crc32.c"
    git -C "$R" show "$3:qrexec-lib/copy-file.c" > "$d/qrexec-lib/copy-file.c"
    [ -n "${4:-}" ] && perl -0pi -e "$4" "$d/qrexec-lib/crc32.c"
    (cd "$d/qrexec-lib" && env -u CFLAGS -u LDFLAGS make -s NO_REBUILD_TABLE=1 libqubes-rpc-filecopy.so.2 >/dev/null) || exit 1
    mkdir -p "$B/libs/$1"
    cp "$d/qrexec-lib/libqubes-rpc-filecopy.so.2" "$d/qrexec-lib/libqubes-pure.so.0" "$B/libs/$1/"
    echo "$1: crc32.c $(sha256sum < "$d/qrexec-lib/crc32.c" | cut -c1-12) copy-file.c $(sha256sum < "$d/qrexec-lib/copy-file.c" | cut -c1-12) $(grep -o 'char buf\[[0-9]*\]' "$d/qrexec-lib/copy-file.c")"
    rm -rf "$d"
}

{
echo "### $(date -u +%FT%TZ) $(hostname) $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2) nproc=$(nproc) load=$(cut -d' ' -f1-3 /proc/loadavg)"
echo "### branch: $(git -C "$R" log --oneline -2 | tr '\n' ' ') base $(git -C "$R" rev-parse --short origin/main); gcc $(gcc -dumpfullversion)"
build stock origin/main origin/main
build crc HEAD origin/main
build buf origin/main HEAD
build both HEAD HEAD
# negative control: final code with a CRC that is off by one bit
build badcrc HEAD HEAD 's/return\( crc32 \^ 0xFFFFFFFF \);/return( (crc32 ^ 0xFFFFFFFF) ^ 1 );/'
gcc -O2 -Wall -Wextra -Werror -I "$R/qrexec-lib" -o "$B/fcpair" "$I/fcpair.c" -L "$B/libs/stock" -l:libqubes-rpc-filecopy.so.2 -Wl,-rpath-link,"$B/libs/stock" || exit 1
gcc -O2 -Wall -Wextra -Werror -o "$B/crcdiff" "$I/crcdiff.c" || exit 1
} 2>&1 | tee "$L/bench-aws-build.txt"

{
echo "### crcdiff stock (upstream main) vs both (this branch), $(date -u +%FT%TZ) load=$(cut -d' ' -f1-3 /proc/loadavg)"
LD_LIBRARY_PATH=$B/libs/stock "$B/crcdiff" "$B/libs/stock/libqubes-rpc-filecopy.so.2" "$B/libs/both/libqubes-rpc-filecopy.so.2" 4096
echo "exit status: $?"
echo "### crcdiff stock vs badcrc (negative control, must report mismatches)"
LD_LIBRARY_PATH=$B/libs/stock "$B/crcdiff" "$B/libs/stock/libqubes-rpc-filecopy.so.2" "$B/libs/badcrc/libqubes-rpc-filecopy.so.2" 16 2>&1 | grep -v "^MISMATCH" | head -5
echo "exit status: ${PIPESTATUS[0]}"
} 2>&1 | tee "$L/crcdiff-aws.txt"

rm -rf "$D"; mkdir -p "$D/src" "$D/dst"
head -c 1073741824 /dev/urandom > "$D/src/data.bin"
{
echo "### fcpair, 1 GiB random file, /dev/shm source and destination, $(date -u +%FT%TZ) load=$(cut -d' ' -f1-3 /proc/loadavg)"
for rep in 1 2; do
    for v in stock buf crc both; do
        echo "## sender=$v receiver=$v (rep $rep)"
        LD_LIBRARY_PATH=$B/libs/stock "$B/fcpair" "$D/src" data.bin "$D/dst" 2 "$B/libs/$v" "$B/libs/$v" 2>&1 | grep -v " uses " 
    done
done
echo "## libraries actually loaded (one round of both)"
LD_LIBRARY_PATH=$B/libs/stock "$B/fcpair" "$D/src" data.bin "$D/dst" 1 "$B/libs/both" "$B/libs/both" 2>&1
} 2>&1 | tee "$L/fcpair-aws.txt"

{
echo "### interoperability: mixed ends, 1 GiB random file, $(date -u +%FT%TZ)"
echo "## sender=stock (upstream main) receiver=both (this branch)"
LD_LIBRARY_PATH=$B/libs/stock "$B/fcpair" "$D/src" data.bin "$D/dst" 2 "$B/libs/stock" "$B/libs/both" 2>&1
echo "exit status: $?"
echo "## sender=both receiver=stock"
LD_LIBRARY_PATH=$B/libs/stock "$B/fcpair" "$D/src" data.bin "$D/dst" 2 "$B/libs/both" "$B/libs/stock" 2>&1
echo "exit status: $?"
echo "## negative control: sender=stock receiver=badcrc (CRC off by one bit), must fail"
LD_LIBRARY_PATH=$B/libs/stock "$B/fcpair" "$D/src" data.bin "$D/dst" 1 "$B/libs/stock" "$B/libs/badcrc" 2>&1
echo "exit status: $?"
echo "## negative control: sender=badcrc receiver=both, must fail"
LD_LIBRARY_PATH=$B/libs/stock "$B/fcpair" "$D/src" data.bin "$D/dst" 1 "$B/libs/badcrc" "$B/libs/both" 2>&1
echo "exit status: $?"
} 2>&1 | tee "$L/interop-aws.txt"
rm -rf "$D"
