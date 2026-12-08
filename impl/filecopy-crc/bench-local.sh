#!/bin/bash
# Real hardware (this disposable qube): small library-level benchmark and interop check.
# 128 MiB random file, everything under this directory, deleted at the end.
set -u
ulimit -c 0
L=/home/user/qubes-perf1/broad-review/tmp-filecopy-crc
B=$L/bin
O=$L/out
D=$L/data
mkdir -p "$O" "$D/src" "$D/dst"

{
echo "### $(date -u +%FT%TZ) $(hostname) $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2) nproc=$(nproc) load=$(cut -d' ' -f1-3 /proc/loadavg)"
echo "### $(rpm -q qubes-utils-libs glibc | tr '\n' ' ') kernel $(uname -r)"
echo "### installed = /usr/lib64/libqubes-rpc-filecopy.so.2 (Fedora build of 4.3.19); stock/crc/buf/both/badcrc = AWS-built (gcc 13, upstream Makefile flags) from upstream main and the branch"
head -c 134217728 /dev/urandom > "$D/src/data.bin"

echo "## crcdiff installed vs both (this branch), 256 MiB stream"
"$B/crcdiff" /usr/lib64/libqubes-rpc-filecopy.so.2 "$B/libs/both/libqubes-rpc-filecopy.so.2" 256
echo "exit status: $?"
echo "## crcdiff installed vs badcrc (negative control, must report mismatches)"
"$B/crcdiff" /usr/lib64/libqubes-rpc-filecopy.so.2 "$B/libs/badcrc/libqubes-rpc-filecopy.so.2" 4 2>&1 | grep -v '^MISMATCH'
echo "exit status: ${PIPESTATUS[0]}"

echo "## fcpair, 128 MiB random file on /home (ext4), packer and unpacker in separate processes"
for rep in 1 2; do
    for v in - stock both; do
        echo "# sender=${v/-/installed} receiver=${v/-/installed} (rep $rep)"
        lib=$v; [ "$v" != - ] && lib=$B/libs/$v
        "$B/fcpair" "$D/src" data.bin "$D/dst" 3 "$lib" "$lib" 2>&1 | grep -v ' uses '
    done
done
for v in buf crc; do
    echo "# sender=$v receiver=$v"
    "$B/fcpair" "$D/src" data.bin "$D/dst" 3 "$B/libs/$v" "$B/libs/$v" 2>&1 | grep -v ' uses '
done

echo "## interoperability with the installed library"
echo "# sender=installed receiver=both"
"$B/fcpair" "$D/src" data.bin "$D/dst" 3 - "$B/libs/both" 2>&1
echo "exit status: $?"
echo "# sender=both receiver=installed"
"$B/fcpair" "$D/src" data.bin "$D/dst" 3 "$B/libs/both" - 2>&1
echo "exit status: $?"
echo "# negative control: sender=installed receiver=badcrc, must fail"
"$B/fcpair" "$D/src" data.bin "$D/dst" 1 - "$B/libs/badcrc" 2>&1
st=$?
echo
echo "exit status: $st"
rm -rf "$D"
echo "### CPU time used by this script and its children: $(awk -v t="$(getconf CLK_TCK)" '{printf "%.1f s", ($14+$15+$16+$17)/t}' /proc/$$/stat)"
} > "$O/realhw-bench.txt" 2>&1
