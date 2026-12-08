#!/bin/bash
# Independent re-run by the Fable verifier (AWS host, user space only).
set -u
ulimit -c 0
RUN=/srv/qubes-lab/runs/perf-broad-20261208
R=$RUN/impl/filecopy-crc/qubes-linux-utils
V=$RUN/verify-fable-filecopy-crc
W=$V/build
SAN="-Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer"
rm -rf "$W"; mkdir -p "$W"
prep() { # name tree [crc from] [copyfile from] [test from]
  local d=$W/$1; mkdir -p "$d"
  git -C "$R" archive "$2" qrexec-lib | tar -x -C "$d" || exit 1
  [ -n "${3:-}" ] && git -C "$R" show "$3:qrexec-lib/crc32.c" > "$d/qrexec-lib/crc32.c"
  [ -n "${4:-}" ] && git -C "$R" show "$4:qrexec-lib/copy-file.c" > "$d/qrexec-lib/copy-file.c"
  [ -n "${5:-}" ] && git -C "$R" show "$5:qrexec-lib/filecopy-test.c" > "$d/qrexec-lib/filecopy-test.c"
  return 0
}
runsan() { # name
  ( cd "$W/$1/qrexec-lib" && export CFLAGS="$SAN" LDFLAGS="-fsanitize=address,undefined" &&
    if make -s CC=gcc NO_REBUILD_TABLE=1 filecopy-test >build.log 2>&1; then
       LD_LIBRARY_PATH=. ./filecopy-test >run.log 2>&1; st=$?
    else st=build-failed; fi
    printf '%-26s san  %s exit=%s\n' "$1" "$(grep -hE '^BUG|Assertion|runtime error|ERROR: AddressSanitizer|error:' build.log run.log 2>/dev/null | head -2 | cut -c1-170 | tr '\n' ' ')" "$st" )
}
S8=perf/filecopy-crc; S4=perf/filecopy-crc-slice4
prep up-finaltest   $S8 origin/main origin/main
prep up-crctest     $S8~1 origin/main origin/main
prep s8-c1          $S8~1
prep s8-final       $S8
prep s4-c1          $S4~1
prep s4-c1-fulltest $S4~1 "" "" $S4
prep s4-final       $S4
prep up-s4test      $S4 origin/main origin/main
prep r43-final      perf/filecopy-crc-release4.3
for s in up-finaltest up-crctest s8-c1 s8-final s4-c1 s4-c1-fulltest s4-final up-s4test r43-final; do runsan $s; done
# verifier mutants (apply to both variants)
mut() { # name base file perl
  prep "$1" "$2"
  perl -0pi -e "$4" "$W/$1/qrexec-lib/$3"
  if cmp -s "$W/$1/qrexec-lib/$3" <(git -C "$R" show "$2:qrexec-lib/$3"); then echo "$1 DID NOT APPLY"; return; fi
  runsan "$1"
}
for v in s8:$S8 s4:$S4; do n=${v%%:*}; b=${v#*:}
 # keep the high bits of a wide previous value but use the fast path (wrong only for len>=step)
 mut vm-$n-wide-keephigh $b crc32.c 's/if \(crc32 == \(uint32_t\)crc32\) \{/unsigned long hi = crc32 & ~0xFFFFFFFFUL; if (1) {/; s/        crc32 = c;\n/        crc32 = hi | c;\n/'
 # last entry of the highest table, lowest bit
 mut vm-$n-last-entry $b crc32.c 'my @m = (); my $n = 0; $n++ while /0x[0-9A-F]{8}/g; my $k = 0; s/0x([0-9A-F]{8})/(++$k == $n) ? sprintf("0x%08X", hex($1) ^ 1) : "0x$1"/ge'
 # mask dropped on one index
 mut vm-$n-nomask $b crc32.c 's/\(\(c >> 8\) \^ byteBuf\[1\]\) & 0xFF/((c >> 8) ^ byteBuf[1])/'
 # two mixed indices use each other shift
 mut vm-$n-shift $b crc32.c 's/\(\(c >> 16\) \^ byteBuf\[2\]\) & 0xFF/((c >> 8) ^ byteBuf[2]) \& 0xFF/'
 # CRC over count bytes instead of ret (short reads)
 mut vm-$n-crc-count $b copy-file.c 's/Crc32_ComputeBuf\(\*crc32, buf, ret\)/Crc32_ComputeBuf(*crc32, buf, count)/'
 # buffer bigger than the pinned chunk
 mut vm-$n-buf128k $b copy-file.c 's/char buf\[65536\]/char buf[131072]/'
 # read one byte too many at the end of a file
 mut vm-$n-plus1 $b copy-file.c 's/count = size - written;/count = size - written + (size - written < 4096);/'
 # CRC skipped for the last short chunk
 mut vm-$n-skip-tail-crc $b copy-file.c 's/if \(crc32\)\n/if (crc32 \&\& ret == (int)sizeof buf)\n/'
done
# original 6 mutants on slice-4 too
mut om-s4-table-entry $S4 crc32.c 'my $n = 0; s/0x([0-9A-F]{8})/(++$n == 3*256+100) ? sprintf("0x%08X", hex($1) ^ 0x10) : "0x$1"/ge'
mut om-s4-swapped $S4 crc32.c 's/crcTable\[2\]\[\(\(c >> 8\) \^ byteBuf\[1\]\) & 0xFF\]/crcTable[1][((c >> 8) ^ byteBuf[1]) \& 0xFF]/; s/crcTable\[1\]\[\(\(c >> 16\) \^ byteBuf\[2\]\) & 0xFF\]/crcTable[2][((c >> 16) ^ byteBuf[2]) \& 0xFF]/'
mut om-s4-no-guard $S4 crc32.c 's/if \(crc32 == \(uint32_t\)crc32\) \{/if (1) {/'
mut om-s4-null0 $S4 crc32.c 's/(    crc32 = inCrc32 \^ 0xFFFFFFFF;\n)/    if (!buf) return 0;\n$1/'
mut om-s4-tail $S4 crc32.c 's/for \(; bufLen > 0; bufLen--, byteBuf\+\+\)/for (; bufLen > 1; bufLen--, byteBuf++)/'
mut om-s4-unbounded $S4 copy-file.c 's/count = size - written;/count = sizeof buf;/'
# plain -O2 libs for the differential and the footprint trace
for s in up:origin/main s8:$S8 s4:$S4; do n=${s%%:*}; t=${s#*:}; prep plain-$n $t
  ( cd $W/plain-$n/qrexec-lib && unset CFLAGS LDFLAGS && make -s CC=gcc NO_REBUILD_TABLE=1 all >build.log 2>&1 && cp libqubes-rpc-filecopy.so.2 $V/lib-$n.so && cp libqubes-pure.so.0 $V/ ) || echo "plain $n build failed"
done
ls -la $V/*.so* | awk '{print $5, $9}'
du -sh $W | cut -f1
