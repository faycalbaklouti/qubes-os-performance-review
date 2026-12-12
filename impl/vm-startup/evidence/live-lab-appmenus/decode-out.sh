#!/bin/bash
# decode-out.sh <raw P2 file> <expected tgz sha256>: cut the base64 block out of the P2 raw log, decode it to
# lab2/dom0-out.tgz, compare its sha256 with the one dom0 printed, unpack to lab2/dom0-out/ and check SHA256SUMS.
set -u
ulimit -v 8000000
B=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/appmenus/lab2
f=$1; want=$2
tr -d '\r' < "$f" | sed -n '/^B64BEGIN$/,/^B64END$/p' | sed '1d;$d' | base64 -d > $B/dom0-out.tgz || { echo "DECODE_FAIL"; exit 1; }
got=$(sha256sum < $B/dom0-out.tgz | cut -d' ' -f1); echo "dom0-out.tgz host=$got dom0=$want"
[ "$got" = "$want" ] && echo "TGZ_SHA_MATCH yes" || { echo "TGZ_SHA_MATCH NO"; exit 1; }
rm -rf $B/dom0-out && mkdir -p $B/dom0-out && tar -xzf $B/dom0-out.tgz -C $B/dom0-out && cd $B/dom0-out && sha256sum -c SHA256SUMS
