#!/bin/bash
# Verifier's extra checks (verify-impl-gui-fable). Writes only under this directory.
set -u
cd "$(dirname "$0")"
SDK=$(cd sdk/root && pwd)
export XORG_SERVER_CFLAGS="-I$SDK/usr/include/xorg -I$SDK/usr/include -I/usr/include/pixman-1 -fvisibility=hidden"
inc=$(cd ../../src/qubes-gui-common/include && pwd)
rm -rf scratch/extra; mkdir -p scratch/extra
echo "## 1. agent: extra pixmap lifetime cases appended to the commit's test (2c9f372)"
git -C qubes-gui-agent-linux archive perf/gui xf86-video-dummy xf86-qubes-common include gui-agent/list.c | tar -x -C scratch/extra
t=scratch/extra/xf86-video-dummy/test
python3 - "$t/test-pixmap-grants.c" extra-agent-test.c <<'PY'
import sys
src = open(sys.argv[1]).read(); extra = open(sys.argv[2]).read()
src = src.replace("int main(void)", extra + "\nint main(void)", 1)
src = src.replace("    test_grant_failure();\n    if (failures)", "    test_grant_failure();\n    test_extra();\n    if (failures)", 1)
assert "test_extra();" in src
open(sys.argv[1], "w").write(src)
PY
grep -q "qubes_destroy_pixmap" $t/driver.h || echo "Bool qubes_destroy_pixmap(PixmapPtr pixmap);" >> $t/driver.h
(cd $t && make -s check 2>&1 | tail -4; echo "exit ${PIPESTATUS[0]}")
echo "## 2. daemon: which vchan call does txrx-vchan.o use, per backend (perf/gui 4144c36, real headers)"
export PKG_CONFIG_PATH=$PWD/sdk/pkgconfig
git -C qubes-gui-daemon archive perf/gui gui-common gui-daemon include | tar -x -C scratch/extra
for b in "" xen socket; do
    rm -f scratch/extra/gui-common/*.o
    make -s -C scratch/extra/gui-daemon ${b:+BACKEND_VMM=$b} CFLAGS="-I$inc" ../gui-common/txrx-vchan.o >/dev/null 2>&1
    echo "BACKEND_VMM=${b:-<unset>}: exit $?; undefined vchan symbols: $(nm -u scratch/extra/gui-common/txrx-vchan.o | awk '/libvchan_(set_blocking|buffer_space|write)/{printf "%s ", $2}')"
done
echo "## 3. daemon: tray test with other compiler flags (table vs per-pixel conversion, 302M pixels)"
for flags in "-O2" "-O2 -march=x86-64-v3" "-O3 -march=x86-64-v3 -ffp-contract=fast"; do
    (cd scratch/extra/gui-daemon && rm -f tests/test-trayicon && make -s check SANITIZE= CFLAGS="-I$inc $flags" 2>&1 | grep -E "wrong|passed|FAIL" | tr "\n" ";"; echo " [$flags] exit ${PIPESTATUS[0]}")
done
