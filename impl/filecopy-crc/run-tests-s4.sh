#!/bin/bash
# Pre-fix / post-fix runs of qrexec-lib/filecopy-test for the PRIMARY series (slicing-by-4 +
# 64 KiB buffer, branch perf/filecopy-crc), AWS host, user space only.
# Writes logs/s4-tests-<state>-<compiler+flags>-<target>.txt and logs/s4-tests-summary.txt
set -u
ulimit -c 0
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/filecopy-crc
R=$I/qubes-linux-utils
W=$I/testbuild
P=perf/filecopy-crc
SAN="-Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer"
cd "$R" || exit 1
rm -rf "$W"; mkdir -p "$W" "$I/logs"
SUMMARY=$I/logs/s4-tests-summary.txt
echo "# $(date -u +%FT%TZ) primary branch $P: $(git rev-parse --short $P~1) $(git rev-parse --short $P) on $(git rev-parse --short origin/main)" > "$SUMMARY"

prepare() { # name tree-ish [crc32.c from] [copy-file.c from] [filecopy-test.c from]
    local d=$W/$1
    mkdir -p "$d"
    git -C "$R" archive "$2" qrexec-lib | tar -x -C "$d" || exit 1
    [ -n "${3:-}" ] && { git -C "$R" show "$3:qrexec-lib/crc32.c" > "$d/qrexec-lib/crc32.c" || exit 1; }
    [ -n "${4:-}" ] && { git -C "$R" show "$4:qrexec-lib/copy-file.c" > "$d/qrexec-lib/copy-file.c" || exit 1; }
    [ -n "${5:-}" ] && { git -C "$R" show "$5:qrexec-lib/filecopy-test.c" > "$d/qrexec-lib/filecopy-test.c" || exit 1; }
    return 0
}

run() { # state cc flags(san|plain) target(filecopy-test|check)
    local d=$W/$1/qrexec-lib log=$I/logs/s4-tests-$1-$2-$3-$4.txt
    (
        echo "### state=$1 cc=$2 flags=$3 target=$4 $(date -u +%FT%TZ) host=$(hostname) $($2 --version | head -1)"
        cd "$d" || exit 1
        rtdir=
        sha256sum crc32.c copy-file.c filecopy-test.c Makefile
        make -s clean >/dev/null 2>&1; rm -f filecopy-test validator-test
        if [ "$3" = san ]; then
            export CFLAGS="$SAN" LDFLAGS="-fsanitize=address,undefined"
            # clang only: the upstream Makefile passes -pie when compiling, which clang
            # reports as an unused argument (a build-flag diagnostic, not a code warning);
            # clang needs the shared sanitizer runtime to link the shared libraries
            if [ "$2" = clang ]; then
                CFLAGS="$CFLAGS -Wno-unused-command-line-argument"
                LDFLAGS="$LDFLAGS -shared-libsan"
                rtdir=$(dirname "$(clang -print-file-name=libclang_rt.asan-x86_64.so)")
            fi
        else
            unset CFLAGS LDFLAGS
        fi
        echo "CFLAGS=${CFLAGS:-<unset>} LDFLAGS=${LDFLAGS:-<unset>} (the Makefile adds -g -O2 -Wall -Wextra -Werror ...)"
        if [ "$4" = check ]; then
            ( time make CC="$2" NO_REBUILD_TABLE=1 check ) 2>&1 | grep -v -E "^($2|libs=)"
            st=${PIPESTATUS[0]}
        else
            if ! make -s CC="$2" NO_REBUILD_TABLE=1 filecopy-test 2>&1; then
                st=build-failed
            else
                ( time LD_LIBRARY_PATH=.${rtdir:+:$rtdir} ./filecopy-test ) 2>&1
                st=$?
            fi
        fi
        echo "exit status: $st"
    ) > "$log" 2>&1
    printf '%-24s %-6s %-5s %-13s %s\n' "$1" "$2" "$3" "$4" "$(grep -E '^(BUG|exit status)|Assertion|runtime error|ERROR: AddressSanitizer' "$log" | tr '\n' ' ')" | tee -a "$SUMMARY"
}

# unmodified upstream library code (origin/main crc32.c and copy-file.c) with the final test
prepare upstream $P origin/main origin/main
# unmodified upstream library code with the CRC-only test of the first commit
prepare upstream-crctest $P~1 origin/main origin/main
# first commit (new CRC, 4 KiB buffer) with its own test, and with the final test
prepare commit1 $P~1
prepare commit1-fulltest $P~1 "" "" $P
# final branch
prepare final $P

for s in upstream upstream-crctest commit1 commit1-fulltest final; do
    run $s gcc san filecopy-test
done
run final clang san filecopy-test
run upstream clang san filecopy-test
run final gcc plain check
run final gcc san check

# Mutants of the final code: each one must make the test fail.
mutate() { # name file perl-expression
    local d=$W/mut-$1
    prepare "mut-$1" $P
    perl -0pi -e "$3" "$d/qrexec-lib/$2"
    if cmp -s "$d/qrexec-lib/$2" "$W/final/qrexec-lib/$2"; then
        echo "mutant $1 did not apply" | tee -a "$SUMMARY"; return
    fi
    (cd "$W/final/qrexec-lib" && diff -u "$2" "$d/qrexec-lib/$2") > "$I/logs/s4-mutant-$1.diff"
    run "mut-$1" gcc san filecopy-test
}
# one bit of one entry of table 3 (entry 99)
mutate table-entry crc32.c 'my $n = 0; s/0x([0-9A-F]{8})/(++$n == 3*256+100) ? sprintf("0x%08X", hex($1) ^ 0x10) : "0x$1"/ge'
# tables 2 and 1 swapped in the 4-byte step
mutate swapped-tables crc32.c 's/crcTable\[2\]\[\(\(c >> 8\)/crcTable[ZZ][((c >> 8)/; s/crcTable\[1\]\[\(\(c >> 16\)/crcTable[2][((c >> 16)/; s/crcTable\[ZZ\]/crcTable[1]/'
# 4-byte step also for previous values wider than 32 bits, even for length 0
mutate no-32bit-guard crc32.c 's/if \(crc32 == \(uint32_t\)crc32\) \{/if (1) {/'
# Gemini's non-empty truncation mutant: 4-byte step (truncating a wide previous value)
# whenever at least 4 bytes are given; length 0 still correct
mutate nonempty-truncation crc32.c 's/if \(crc32 == \(uint32_t\)crc32\) \{/if (bufLen >= 4) {/'
# zlib-like NULL handling
mutate null-returns-0 crc32.c 's/(    crc32 = inCrc32 \^ 0xFFFFFFFF;\n)/    if (!buf) return 0;\n$1/'
# last byte of the tail skipped
mutate tail-off-by-one crc32.c 's/for \(; bufLen > 0; bufLen--, byteBuf\+\+\)/for (; bufLen > 1; bufLen--, byteBuf++)/'
# copy_file() reads a full buffer even near the end of the file
mutate unbounded-read copy-file.c 's/count = size - written;/count = sizeof buf;/'

# ILP32: crc32.c must compile without warnings where unsigned long is 32 bits
# (no 32-bit libc here, so stdio.h/stdlib.h are dropped; crc32.c uses neither)
{
    echo "### -m32 compile check of crc32.c ($P), gcc $(gcc -dumpfullversion)"
    sed '/#include <stdio.h>/d; /#include <stdlib.h>/d' "$W/final/qrexec-lib/crc32.c" |
        gcc -m32 -ffreestanding -include stddef.h -O2 -Wall -Wextra -Werror \
            -Wmissing-declarations -Wmissing-prototypes -c -x c - -o "$W/crc32-m32.o" &&
        echo "OK, $(file -b "$W/crc32-m32.o" | cut -d, -f1-2)"
} > "$I/logs/s4-tests-m32-compile.txt" 2>&1
echo "m32 compile: $(tail -1 "$I/logs/s4-tests-m32-compile.txt")" | tee -a "$SUMMARY"
