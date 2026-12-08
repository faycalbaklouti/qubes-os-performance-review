#!/bin/bash
# Pre-fix / post-fix runs of qmemman/meminfo-writer-test (qubes-linux-utils).
# Variant "upstream": meminfo-writer.c from origin/main + the new test and Makefile.
# Variant "fixed": working tree of perf/vm-idle.
set -u
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
R=$I/qubes-linux-utils
S=$I/scratch
for v in upstream fixed; do
    rm -rf "$S/mw-$v"; mkdir -p "$S/mw-$v"
    cp "$R"/qmemman/Makefile "$R"/qmemman/meminfo-writer-test.c "$S/mw-$v/"
    if [ "$v" = upstream ]; then
        git -C "$R" show origin/main:qmemman/meminfo-writer.c > "$S/mw-$v/meminfo-writer.c"
    else
        cp "$R"/qmemman/meminfo-writer.c "$S/mw-$v/"
    fi
done
for v in upstream fixed; do
    for cfg in plain gcc-asan-ubsan clang-asan-ubsan clang-strict; do
        echo "===== $v / $cfg"
        make -s -C "$S/mw-$v" clean
        case $cfg in
        plain) make -s -C "$S/mw-$v" check ;;
        gcc-asan-ubsan) CFLAGS="-fsanitize=address,undefined -fno-omit-frame-pointer" LDFLAGS="-fsanitize=address,undefined" make -s -C "$S/mw-$v" check ;;
        clang-asan-ubsan) CFLAGS="-fsanitize=address,undefined -fno-omit-frame-pointer" LDFLAGS="-fsanitize=address,undefined" make -s -C "$S/mw-$v" CC=clang check ;;
        # every UBSan check fatal, except the misaligned load in parse() that predates this change
        clang-strict) CFLAGS="-fsanitize=address,undefined -fno-sanitize=alignment -fno-sanitize-recover=all -fno-omit-frame-pointer" LDFLAGS="-fsanitize=address,undefined" make -s -C "$S/mw-$v" CC=clang check ;;
        esac
        echo "exit status: $?"
    done
done
