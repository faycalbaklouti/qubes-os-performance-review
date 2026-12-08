#!/bin/bash
set -e
W=/srv/qubes-lab/runs/perf-broad-20261208/verify-fable/vm-idle/qb
R=/srv/qubes-lab/runs/perf-broad-20261208
cd $W
P=$W/prefix; mkdir -p $P/lib/pkgconfig $P/include/vchan-socket
cp vs/vchan/libvchan-socket.so $P/lib/; cp vs/vchan/libvchan.h $P/include/vchan-socket/
sed -e "s/@VERSION@/4.1.0/" -e "s:@PREFIX@:$P:" -e "s:@LIBDIR@:$P/lib:" -e "s:@INCLUDEDIR@:$P/include:" vs/vchan/vchan-socket.pc.in > $P/lib/pkgconfig/vchan-socket.pc
cp $P/lib/pkgconfig/vchan-socket.pc $P/lib/pkgconfig/vchan.pc; export PKG_CONFIG_PATH=$P/lib/pkgconfig
for t in orig patched; do
  rm -rf $t; rsync -a --exclude .git $R/src/qubes-core-qrexec/ $t/
  [ $t = patched ] && cp $R/bench/vm-idle/qrexec/qrexec-agent.c $t/agent/qrexec-agent.c
  for d in libqrexec agent daemon; do
    CFLAGS="-g -O1 -fsanitize=address,undefined -U_FORTIFY_SOURCE" LDFLAGS="-fsanitize=address,undefined -L$P/lib -Wl,-rpath,$P/lib -Wl,-rpath,$W/$t/libqrexec" make -C $t/$d BACKEND_VMM=socket CC=clang PANDOC=true > $W/build-$t-$d.log 2>&1 || { echo "BUILD FAIL $t $d"; tail -4 $W/build-$t-$d.log; exit 1; }
  done
  ls -la $t/agent/qrexec-agent
done
du -sh $W
