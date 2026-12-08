#!/bin/bash
# Lab only (AWS host): build libqubes-rpc-filecopy.so.2 from qubes-linux-utils v4.3.19 (the
# version installed in the fedora-44 qubes; these files are identical on main) in 4 variants.
set -euo pipefail
B=/srv/qubes-lab/runs/perf-broad-20261208/qrexec-io/build
cd $B
for v in stock buf64 crcz both; do
  rm -rf v-$v && cp -a lu-4.3.19/qrexec-lib v-$v
  cd v-$v
  if [ $v = buf64 ] || [ $v = both ]; then
    sed -i 's/^    char buf\[4096\];$/    char buf[65536];/' copy-file.c
    grep -q 'char buf\[65536\]' copy-file.c
  fi
  if [ $v = crcz ] || [ $v = both ]; then
    python3 - <<'PY'
import re
s = open("crc32.c").read()
start = s.index("unsigned long Crc32_ComputeBuf( unsigned long inCrc32, const void *buf,\n                                       size_t bufLen )\n{")
end = s.index("return( crc32 ^ 0xFFFFFFFF );\n}", start) + len("return( crc32 ^ 0xFFFFFFFF );\n}")
s = s[:start] + """unsigned long Crc32_ComputeBuf( unsigned long inCrc32, const void *buf,
                                       size_t bufLen )
{
    /* Same CRC-32 (IEEE 802.3, reflected, pre- and post-inverted) as the
     * former table loop, computed by zlib, which is several times faster. */
    return crc32_z(inCrc32, buf, bufLen);
}""" + s[end:]
s = s.replace("#include <stdlib.h>\n", "#include <stdlib.h>\n#include <zlib.h>\n", 1)
open("crc32.c", "w").write(s)
PY
    sed -i 's/^\t\$(CC) -shared \$(LDFLAGS) -Wl,-soname,\$@ -o \$@ \$^$/\t$(CC) -shared $(LDFLAGS) -Wl,-soname,$@ -o $@ $^ -lz/' Makefile
    grep -q -- '-o $@ $^ -lz' Makefile
  fi
  make -s NO_REBUILD_TABLE=1 libqubes-rpc-filecopy.so.2 >/dev/null
  ls -la libqubes-rpc-filecopy.so.2 | awk '{print "'$v'", $5}'
  cd $B
done
diff -u v-stock/crc32.c v-both/crc32.c | head -60 > crc32.diff || true
diff -u v-stock/copy-file.c v-both/copy-file.c > copy-file.diff || true
diff -u v-stock/Makefile v-both/Makefile > makefile.diff || true
cat copy-file.diff makefile.diff | head -40
