#!/bin/bash
# Fable verifier, real hardware (this disposable qube): slicing-by-4 endpoints next to stock and slicing-by-8.
set -u; ulimit -c 0
L=/home/user/qubes-perf1/vfy-filecopy-crc-fable; B=$L/bin; D=$L/data
mkdir -p "$D/src" "$D/dst"
{
echo "### $(date -u +%FT%TZ) $(hostname) $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2) nproc=$(nproc) load=$(cut -d' ' -f1-3 /proc/loadavg)"
echo "### libs: AWS-built by the implementer (bench/libs), .text/.rodata identical to the verifier's own builds of main / perf/filecopy-crc / perf/filecopy-crc-slice4"
head -c 134217728 /dev/urandom > "$D/src/data.bin"
for v in s4 both; do
  echo "## crcdiff stock vs $v, 64 MiB stream"
  "$B/crcdiff" "$B/libs/stock/libqubes-rpc-filecopy.so.2" "$B/libs/$v/libqubes-rpc-filecopy.so.2" 64 | grep -v 'Crc32_ComputeBuf from'
done
echo "## fcpair, 128 MiB random file on /home (ext4), interleaved"
for rep in 1 2; do
  for v in stock s4 both; do
    echo "# sender=$v receiver=$v (rep $rep)"
    "$B/fcpair" "$D/src" data.bin "$D/dst" 3 "$B/libs/$v" "$B/libs/$v" 2>&1 | grep -v ' uses '
  done
done
rm -rf "$D"
echo "### CPU time used: $(awk -v t="$(getconf CLK_TCK)" '{printf "%.1f s", ($14+$15+$16+$17)/t}' /proc/$$/stat); load=$(cut -d' ' -f1-3 /proc/loadavg)"
} > "$L/realhw-s4.txt" 2>&1
