#!/bin/bash
# Build the simulation harness against each meminfo-writer.c variant and run all scenarios.
set -u
cd "$(dirname "$0")"
# -fno-sanitize=alignment: pre-existing upstream misaligned type-punned load in parse() (meminfo-writer.c:49), untouched by the patch
CFLAGS="-Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined -fno-sanitize=alignment -fno-sanitize-recover=all -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -DUSE_XENSTORE_H"
for v in r43-v4.3.19 r43-adaptive upstream-main swapfix swapfix-adaptive; do
    gcc $CFLAGS -DMW_SOURCE="\"../variants/$v/meminfo-writer.c\"" -o sim-$v sim.c || { echo "BUILD FAILED $v"; exit 1; }
done
total=0
for v in r43-v4.3.19 r43-adaptive upstream-main swapfix swapfix-adaptive; do
    echo "===== variant $v"
    for s in idle idle-large nearfull drift balloon burst burst-tight swap; do
        case "$v:$s" in r43*:swap) continue;; esac
        ./sim-$v $s; rc=$?; total=$((total + rc))
        echo "  -> $s: $rc failed assertion(s)"
    done
    for sc in burst burst-tight; do lat=""
    for off in $(seq 0 50 950); do
        l=$(./sim-$v $sc $off | sed -n "s/burst_latency_ms=//p")
        lat="$lat $l"
    done
    echo "$lat" | awk -v v=$v -v sc=$sc "{s=0; m=0; for(i=1;i<=NF;i++){s+=\$i; if(\$i>m)m=\$i}; printf \"%s detection latency over 20 phases (%s): mean %.0f ms, max %.0f ms\\n\", sc, v, s/NF, m}"; done
done
echo "TOTAL failed assertions across variants: $total"
