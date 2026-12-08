#!/bin/bash
# Alternative branch perf/filecopy-crc-slice4 (slicing-by-4): unit test with sanitizers,
# old-vs-new differential incl. a >4 GiB stream, and the library-level endpoint benchmark.
set -u
ulimit -c 0
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/filecopy-crc
R=$I/qubes-linux-utils
W=$I/testbuild-s4
B=$I/bench
D=/dev/shm/filecopy-crc-bench
rm -rf "$W"; mkdir -p "$W"
git -C "$R" archive perf/filecopy-crc-slice4 qrexec-lib | tar -x -C "$W"
{
echo "### perf/filecopy-crc-slice4 $(git -C "$R" log --oneline -2 perf/filecopy-crc-slice4 | tr '\n' ' ') $(date -u +%FT%TZ)"
cd "$W/qrexec-lib" || exit 1
export CFLAGS="-Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer" LDFLAGS="-fsanitize=address,undefined"
echo "## make check (validator-test + filecopy-test), gcc, ASan+UBSan"
( time make NO_REBUILD_TABLE=1 check ) 2>&1 | grep -v -E '^(gcc|libs=)'
echo "exit status: ${PIPESTATUS[0]}"
unset CFLAGS LDFLAGS
make -s clean; rm -f filecopy-test validator-test
make -s NO_REBUILD_TABLE=1 libqubes-rpc-filecopy.so.2 >/dev/null || exit 1
mkdir -p "$B/libs/s4"; cp libqubes-rpc-filecopy.so.2 libqubes-pure.so.0 "$B/libs/s4/"
echo "## crcdiff stock vs s4 (>4 GiB stream)"
LD_LIBRARY_PATH=$B/libs/stock "$B/crcdiff" "$B/libs/stock/libqubes-rpc-filecopy.so.2" "$B/libs/s4/libqubes-rpc-filecopy.so.2" 4096
echo "exit status: $?"
rm -rf "$D"; mkdir -p "$D/src" "$D/dst"
head -c 1073741824 /dev/urandom > "$D/src/data.bin"
echo "## fcpair 1 GiB, interleaved: stock, s4 (slice-by-4 + 64 KiB), both (slice-by-8 + 64 KiB); load $(cut -d' ' -f1-3 /proc/loadavg)"
for rep in 1 2; do
    for v in stock s4 both; do
        echo "# sender=$v receiver=$v (rep $rep)"
        LD_LIBRARY_PATH=$B/libs/stock "$B/fcpair" "$D/src" data.bin "$D/dst" 2 "$B/libs/$v" "$B/libs/$v" 2>&1 | grep -v ' uses '
    done
done
echo "# interop sender=stock receiver=s4, sender=s4 receiver=stock"
LD_LIBRARY_PATH=$B/libs/stock "$B/fcpair" "$D/src" data.bin "$D/dst" 1 "$B/libs/stock" "$B/libs/s4" 2>&1 | grep -v ' uses '
LD_LIBRARY_PATH=$B/libs/stock "$B/fcpair" "$D/src" data.bin "$D/dst" 1 "$B/libs/s4" "$B/libs/stock" 2>&1 | grep -v ' uses '
rm -rf "$D"
} > "$I/logs/alt-slice4-aws.txt" 2>&1
rm -rf "$W"
