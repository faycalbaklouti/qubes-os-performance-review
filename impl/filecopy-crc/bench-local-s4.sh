#!/bin/bash
# Real hardware (this disposable qube): slicing-by-4 series (primary), library level.
# 128 MiB random file, everything under this directory, deleted at the end.
set -u
ulimit -c 0
L=/home/user/qubes-perf1/broad-review/tmp-filecopy-crc
B=$L/bin
O=$L/out
D=$L/data
mkdir -p "$O" "$D/src" "$D/dst"
run() { # rounds sender-lib receiver-lib  ("-" = installed system library)
    local s=$2 r=$3
    [ "$s" != - ] && s=$B/libs/$s
    [ "$r" != - ] && r=$B/libs/$r
    "$B/fcpair" "$D/src" data.bin "$D/dst" "$1" "$s" "$r" 2>&1 | grep -v ' uses '
}
{
echo "### $(date -u +%FT%TZ) $(hostname) $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2) nproc=$(nproc) load=$(cut -d' ' -f1-3 /proc/loadavg)"
echo "### $(rpm -q qubes-utils-libs glibc.x86_64 | tr '\n' ' ') kernel $(uname -r)"
echo "### installed = /usr/lib64/libqubes-rpc-filecopy.so.2 (Fedora build of 4.3.19); AWS-built (gcc 13, upstream Makefile flags): stock = upstream main, s4crc = slicing-by-4 + 4 KiB buffer (commit 1), s4both = slicing-by-4 + 64 KiB (commits 1+2), s4badcrc = s4both with the CRC off by one bit"
sha256sum /usr/lib64/libqubes-rpc-filecopy.so.2 "$B"/libs/*/libqubes-rpc-filecopy.so.2 | sed "s|$B/libs/||" | cut -c1-16,65-
head -c 134217728 /dev/urandom > "$D/src/data.bin"
echo "## crcdiff installed vs s4both: 296 337 cases + 64 MiB stream (old 4 KiB pieces, new 64 KiB pieces)"
"$B/crcdiff" /usr/lib64/libqubes-rpc-filecopy.so.2 "$B/libs/s4both/libqubes-rpc-filecopy.so.2" 64 | grep -v ': Crc32_ComputeBuf from'
echo "exit status: ${PIPESTATUS[0]}"
echo "## fcpair, 128 MiB random file on /home (ext4); same library on both ends unless noted"
for rep in 1 2; do
    echo "# installed (rep $rep)"; run 3 - -
    echo "# s4both (rep $rep)";    run 3 s4both s4both
done
echo "# stock (upstream main rebuilt like the s4 builds)"; run 3 stock stock
echo "# s4crc (commit 1 only)"; run 3 s4crc s4crc
echo "## mixed ends with the installed library"
echo "# sender=installed receiver=s4both"; run 2 - s4both; echo "exit status: ${PIPESTATUS[0]}"
echo "# sender=s4both receiver=installed"; run 2 s4both -; echo "exit status: ${PIPESTATUS[0]}"
echo "# negative control: sender=installed receiver=s4badcrc, must fail"; run 1 - s4badcrc; st=${PIPESTATUS[0]}; echo; echo "exit status: $st"
rm -rf "$D"
echo "### CPU time used by this script and its children: $(awk -v t="$(getconf CLK_TCK)" '{printf "%.1f s", ($14+$15+$16+$17)/t}' /proc/$$/stat)"
} > "$O/realhw-s4-bench.txt" 2>&1
