#!/bin/bash
# Runs inside the Fedora 44 container started by build/build.sh.
# Builds dummyqbs_drv.so from the qubes-gui-agent SRPM twice (stock, and stock + the patch) with the
# Makefile rule the spec's "make appvm" uses and Fedora's %set_build_flags, runs the patch's unit test
# before and after, and compares the stock rebuild with the driver shipped in the binary RPM.
# Usage (inside the container): in-container.sh VERSION-RELEASE /out/PATCH-FILE
set -euo pipefail
VER=$1
PATCH=$2
NAME=qubes-gui-agent
OUT=/out
SRPMS=/srpms
W=/work
DRV=xf86-video-dummy/src/.libs/dummyqbs_drv.so
step() { printf '\n### %s\n' "$*"; }

step "install build dependencies (Fedora 44)"
dnf -y -q --setopt=keepcache=True --setopt=install_weak_deps=False install \
    rpm-build redhat-rpm-config gcc make autoconf automake libtool pkgconf-pkg-config \
    xorg-x11-util-macros xorg-x11-server-devel mesa-libgbm-devel libdrm-devel xen-devel \
    libasan libubsan elfutils binutils patch cpio git-core diffutils findutils curl
for p in gcc binutils redhat-rpm-config annobin-plugin-gcc xorg-x11-server-devel xorg-x11-util-macros \
    xen-devel mesa-libgbm-devel libdrm-devel; do
    rpm -q "$p" || true
done | tee "$OUT/build-env.txt"
grep -h '^VERSION=' /etc/os-release | tee -a "$OUT/build-env.txt"

step "RPM signatures (Qubes release 4.3 signing key from keys.qubes-os.org)"
KEYURL=https://keys.qubes-os.org/keys/qubes-release-4.3-signing-key.asc
if curl -fsS -o /tmp/qubes-4.3.asc "$KEYURL" && rpm --import /tmp/qubes-4.3.asc; then
    for r in "$SRPMS/$NAME-$VER.src.rpm" "$SRPMS/$NAME-$VER.x86_64.rpm"; do
        if out=$(rpm -K "$r" 2>&1); then
            echo "signature OK: $out"
        elif grep -q -i -e 'MISSING KEY' -e 'NOKEY' <<<"$out"; then
            echo "signature NOT VERIFIED (key not the signer): $out"
        else
            echo "signature BAD: $out"
            exit 1
        fi
    done | tee "$OUT/signatures.txt"
else
    echo "signature NOT VERIFIED: could not fetch or import $KEYURL" | tee "$OUT/signatures.txt"
fi

step "unpack $NAME-$VER.src.rpm"
rm -rf "$W"
mkdir -p "$W/srpm" "$W/stock" "$W/patched" "$W/stock-test" "$W/shipped"
(cd "$W/srpm" && rpm2cpio "$SRPMS/$NAME-$VER.src.rpm" | cpio -idm --quiet)
TAR=$(ls "$W"/srpm/"$NAME"-*.tar.gz)
for t in stock patched stock-test; do tar -xf "$TAR" -C "$W/$t"; done
DRVC=$(find "$W/stock" -maxdepth 4 -path '*/xf86-video-dummy/src/dummy_driver.c' -print -quit)
TOP=${DRVC#"$W"/stock/}
TOP=${TOP%/xf86-video-dummy/src/dummy_driver.c}
sed -n '/^%build/,/^%install/p' "$W"/srpm/*.spec | tee "$OUT/spec-build-section.txt"
(cd "$W/shipped" && rpm2cpio "$SRPMS/$NAME-$VER.x86_64.rpm" | cpio -idm --quiet "./usr/lib64/xorg/modules/drivers/dummyqbs_drv.so")
cp "$W/shipped/usr/lib64/xorg/modules/drivers/dummyqbs_drv.so" "$OUT/dummyqbs_drv.shipped.so"

step "does the patch apply to $TOP? (no fuzz allowed)"
{
    echo "patch: $(basename "$PATCH") sha256 $(sha256sum < "$PATCH" | cut -d' ' -f1)"
    echo "pre-image blob in the patch: $(awk '/^diff --git a\/xf86-video-dummy\/src\/dummy_driver.c/ {f=1} f && /^index / {print; exit}' "$PATCH")"
    echo "blob of $TOP/xf86-video-dummy/src/dummy_driver.c: $(git hash-object "$W/stock/$TOP/xf86-video-dummy/src/dummy_driver.c")"
    cd "$W/patched/$TOP"
    git apply --check -v "$PATCH" 2>&1
    patch -p1 --dry-run --fuzz=0 < "$PATCH"
    patch -p1 --fuzz=0 --no-backup-if-mismatch < "$PATCH" > /dev/null
    echo "RESULT: applies cleanly (git apply --check and patch --fuzz=0)"
} 2>&1 | tee "$OUT/patch-check.log"

build_driver() {
    local label=$1 tree=$2
    step "build $label driver ($TOP, Makefile rule of 'make appvm', Fedora %set_build_flags)"
    (
        cd "$tree"
        eval "$(rpm --eval '%{set_build_flags}')"
        echo "CFLAGS=$CFLAGS"
        echo "LDFLAGS=$LDFLAGS"
        make xf86-qubes-common/libxf86-qubes-common.so "$DRV"
    ) > "$OUT/build-$label.log" 2>&1 || { tail -30 "$OUT/build-$label.log"; exit 1; }
    echo "warnings: $(grep -c 'warning:' "$OUT/build-$label.log" || true)"
    mkdir -p "$OUT/unstripped" "$OUT/debug"
    cp "$tree/$DRV" "$OUT/unstripped/dummyqbs_drv.$label.so"
    eu-strip --remove-comment -f "$OUT/debug/dummyqbs_drv.$label.so.debug" \
        -o "$OUT/dummyqbs_drv.$label.so" "$tree/$DRV"
}
build_driver stock "$W/stock/$TOP"
build_driver patched "$W/patched/$TOP"

run_unit_test() {
    local label=$1 dir=$2 cflags=$3 rc=0
    (cd "$dir" && make clean > /dev/null && make check CFLAGS="$cflags") > "$OUT/unit-test-$label.log" 2>&1 || rc=$?
    echo "### make check CFLAGS='$cflags' exit status: $rc" >> "$OUT/unit-test-$label.log"
    echo "$label: exit $rc, $(grep -c '^ok:' "$OUT/unit-test-$label.log" || true) ok, $(grep -c '^FAIL:' "$OUT/unit-test-$label.log" || true) FAIL lines; last line: $(grep -v '^###' "$OUT/unit-test-$label.log" | tail -1)"
}
step "unit test of the patch, Fedora 44 headers: stock source + test files only, then patched"
cp -a "$W/patched/$TOP/xf86-video-dummy/test" "$W/stock-test/$TOP/xf86-video-dummy/"
DEMOTE=-Wno-error=unused-but-set-variable
{
    echo "# 1. strict, exactly as the patch's Makefile builds it (driver source with -Wall -Werror)"
    run_unit_test strict-before-stock "$W/stock-test/$TOP/xf86-video-dummy/test" ""
    run_unit_test strict-after-patched "$W/patched/$TOP/xf86-video-dummy/test" ""
    echo "# 2. CFLAGS=$DEMOTE: only the pre-existing 'Base set but not used' diagnostic of gcc 16 in"
    echo "#    DUMMYAdjustFrame() stays a warning (still printed); every other warning is still an error"
    run_unit_test demoted-before-stock "$W/stock-test/$TOP/xf86-video-dummy/test" "$DEMOTE"
    run_unit_test demoted-after-patched "$W/patched/$TOP/xf86-video-dummy/test" "$DEMOTE"
} | tee "$OUT/unit-test-summary.txt"

step "compare builds"
cd "$OUT"
{
    echo "== sha256"
    sha256sum dummyqbs_drv.shipped.so dummyqbs_drv.stock.so dummyqbs_drv.patched.so
    for f in shipped stock patched; do
        objcopy -O binary --only-section=.text "dummyqbs_drv.$f.so" "/tmp/text.$f"
        nm -D --undefined-only "dummyqbs_drv.$f.so" | awk '{print $2}' | sort > "/tmp/undef.$f"
        nm -D --defined-only "dummyqbs_drv.$f.so" | awk '{print $3}' | sort > "/tmp/def.$f"
        echo "$f: .text $(stat -c %s "/tmp/text.$f") bytes sha256 $(sha256sum < "/tmp/text.$f" | cut -c1-16)," \
            "$(wc -l < "/tmp/undef.$f") undefined and $(wc -l < "/tmp/def.$f") defined dynamic symbols"
    done
    norm() {
        objdump -d --no-show-raw-insn "$1" | sed -E 's/^ *[0-9a-f]+:\s*//; s/[0-9a-f]{3,}( <[^>]*>)?/ADDR/g' | grep -v -E '^$|file format'
    }
    norm dummyqbs_drv.shipped.so > /tmp/norm.shipped
    norm dummyqbs_drv.stock.so > /tmp/norm.stock
    echo "== shipped vs stock, whole disassembly with addresses and 3+ digit hex numbers masked:" \
        "$(wc -l < /tmp/norm.shipped) vs $(wc -l < /tmp/norm.stock) lines, $(diff /tmp/norm.shipped /tmp/norm.stock | grep -c '^[<>]' || true) differing"
    for pair in "shipped stock" "stock patched"; do
        set -- $pair
        echo "== $1 vs $2"
        if cmp -s "/tmp/text.$1" "/tmp/text.$2"; then echo ".text identical"; else echo ".text differs"; fi
        if diff -u "/tmp/undef.$1" "/tmp/undef.$2" > /tmp/d; then echo "undefined dynamic symbols identical"; else cat /tmp/d; fi
        if diff -u "/tmp/def.$1" "/tmp/def.$2" > /tmp/d; then echo "defined dynamic symbols identical"; else cat /tmp/d; fi
    done
    echo "== functions whose size differs between the stock and patched builds (unstripped)"
    join -j1 <(nm -S --defined-only unstripped/dummyqbs_drv.stock.so | awk 'NF==4 && $3 ~ /[tT]/ {print $4, strtonum("0x"$2)}' | sort) \
             <(nm -S --defined-only unstripped/dummyqbs_drv.patched.so | awk 'NF==4 && $3 ~ /[tT]/ {print $4, strtonum("0x"$2)}' | sort) \
        | awk '$2 != $3 {print "  " $1 ": " $2 " -> " $3 " bytes"; n++} END {print "  (" n+0 " function(s) differ)"}'
    echo "== qubes_create_pixmap, stock vs patched (addresses masked); the patch adds the comparison with"
    echo "   CREATE_PIXMAP_USAGE_BACKING_PIXMAP (2) and the branch to fbCreatePixmap()"
    for v in stock patched; do
        objdump -d --no-show-raw-insn "unstripped/dummyqbs_drv.$v.so" \
            | awk '/<qubes_create_pixmap>:$/ {p=1} p && /^$/ {p=0} p' \
            | sed -E 's/^ *[0-9a-f]+:\s*//; s/0x[0-9a-f]{3,}|[0-9a-f]{4,}( <[^>]*>)?/ADDR/g' > "/tmp/fn.$v"
    done
    diff /tmp/fn.stock /tmp/fn.patched | sed 's/^/   /' || true
} 2>&1 | tee compare.txt

sha256sum dummyqbs_drv.stock.so dummyqbs_drv.patched.so dummyqbs_drv.shipped.so > SHA256SUMS
step "done: $OUT"
cat SHA256SUMS
