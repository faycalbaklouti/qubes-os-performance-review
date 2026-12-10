#!/bin/bash
# Runs inside the capped Fedora 41 container started by build/build.sh. Mounts: /kit = guid/ (read-only),
# /rpms = build/cache/rpms (read-only), /src = build/work/VERSION-RELEASE (read-only), /out = build/out/VERSION-RELEASE.
# Steps: RPM signatures with the pinned Qubes 4.3 key; SRPM source against the signed tag; rpmbuild of the SRPM
# twice with the reproducible-build settings of the shipped RPM (stock, and stock + the release4.3 patch); the
# patch's model test before and after with the same compiler; stock rebuild against the shipped binary; arm
# marker appended to each rebuilt binary; dom0 kernel config and vchan library offsets for the kit's uprobes.
set -euo pipefail
VR=$1
VER=${VR%%-*}
NAME=qubes-gui-daemon
PATCH=$(ls /kit/build/patches/release4.3/gui-0001-*.patch)
KERNEL_VR=${KERNEL_VR:-6.18.64-1.qubes.fc41}
XEN_LIBS_VR=${XEN_LIBS_VR:-4.19.6-7.fc41}
W=/work
OUT=/out
export LC_ALL=C
mkdir -p "$W" "$OUT/logs" "$OUT/stock" "$OUT/patched" "$OUT/distro" "$OUT/libs"
step() { printf '\n### %s %s\n' "$(date -u +%H:%M:%S)" "$*"; }
die() { echo "ERROR: $*" >&2; exit 1; }
unrpm() {
    local rpm=$1 dir=$2
    shift 2
    rpm2cpio "$rpm" > "$W/payload.cpio"
    (cd "$dir" && cpio -idm --quiet "$@" < "$W/payload.cpio")
    rm -f "$W/payload.cpio"
}
# shellcheck source=/dev/null
. /src/source.env

step "repositories: Fedora 41 archive and Qubes R4.3 dom0 (gpgcheck=1; repo_gpgcheck=1 for Qubes)"
rm -f /etc/yum.repos.d/fedora*.repo
cp /kit/build/fedora41-archive.repo /kit/build/qubes-dom0.repo /etc/yum.repos.d/
DNF=(dnf -y -q --setopt=keepcache=True --setopt=install_weak_deps=False)
"${DNF[@]}" install rpm-build redhat-rpm-config gcc make binutils elfutils patch git-core diffutils findutils \
    python3 cpio file which libasan libubsan

step "RPM signatures (Qubes OS Release 4.3 Signing Key $RELEASE_KEY_FPR)"
rpmkeys --import /kit/build/keys/qubes-release-4.3-signing-key.asc
for r in "/rpms/$NAME-$VR.src.rpm" "/rpms/$NAME-$VR.x86_64.rpm" "/rpms/$NAME-debuginfo-$VR.x86_64.rpm"; do
    if rpmkeys -K "$r" > "$W/k" 2>&1 && grep -q 'signatures OK' "$W/k"; then
        echo "SIGNATURE OK: $(cat "$W/k")"
        rpmkeys -Kv "$r" | sed 's/^/    /'
    else
        echo "SIGNATURE FAILED: $(cat "$W/k")"
        exit 1
    fi
done | tee "$OUT/signatures.txt"

step "shipped /usr/bin/qubes-guid and its compiler (DW_AT_producer of the signed debuginfo)"
rm -rf "$W/shipped" && mkdir -p "$W/shipped"
unrpm "/rpms/$NAME-$VR.x86_64.rpm" "$W/shipped" ./usr/bin/qubes-guid
unrpm "/rpms/$NAME-debuginfo-$VR.x86_64.rpm" "$W/shipped"
cp "$W/shipped/usr/bin/qubes-guid" "$OUT/distro/qubes-guid"
cp "$(find "$W/shipped/usr/lib/debug" -name 'qubes-guid-*.debug' | head -1)" "$OUT/distro/qubes-guid.debug"
rpm -qp --qf '[%{FILEMODES:perms} %{FILEUSERNAME}:%{FILEGROUPNAME} %{FILEDIGESTS} %{FILENAMES}\n]' \
    "/rpms/$NAME-$VR.x86_64.rpm" | grep ' /usr/bin/qubes-guid$' | tee "$OUT/distro/rpm-file-entry.txt"
rpm -qp --qf 'BUILDHOST=%{BUILDHOST}\nBUILDTIME=%{BUILDTIME:date}\n' "/rpms/$NAME-$VR.x86_64.rpm" | tee "$OUT/distro/rpm-build-info.txt"
producers() { readelf --debug-dump=info "$1" 2> /dev/null | sed -n 's/.*DW_AT_producer *: *(indirect string, offset: 0x[0-9a-f]*): *//p' | sort | uniq -c; }
producers "$OUT/distro/qubes-guid.debug" | tee "$OUT/distro/producers.txt"
CC_HERE=$(gcc --version | head -1)
echo "container compiler: $CC_HERE ($(rpm -q gcc))"
CC_WANT=$(grep -o -E 'GNU C[0-9]* [0-9.]+ [0-9]+ \(Red Hat [^)]*\)' "$OUT/distro/producers.txt" | sed -E 's/^GNU C[0-9]* //' | sort -u | head -1)
if [ -n "$CC_WANT" ] && [[ $CC_HERE == *"$CC_WANT"* ]]; then
    echo "COMPILER MATCH: the shipped debuginfo names $CC_WANT, the container's gcc"
else
    echo "COMPILER MISMATCH: shipped debuginfo names '${CC_WANT:-nothing}', container has '$CC_HERE'"
fi | tee "$OUT/compiler.txt"

step "SRPM source against the signed tag $SOURCE_TAG ($SOURCE_COMMIT; $SOURCE_TAG_SIGNATURE)"
rm -rf "$W/srpm" "$W/cmp" && mkdir -p "$W/srpm" "$W/cmp/srpm" "$W/cmp/tag"
unrpm "/rpms/$NAME-$VR.src.rpm" "$W/srpm"
find "$W/srpm" -maxdepth 1 -type f -printf '%s %f\n' | sort -k2 | tee "$OUT/srpm-contents.txt"
TARBALL=$(ls "$W"/srpm/*.tar.gz)
SPEC_SRC=$(ls "$W"/srpm/*.spec)
tar -xzf "$TARBALL" -C "$W/cmp/srpm"
tar -xf "/src/git-$SOURCE_TAG.tar" -C "$W/cmp/tag"
GITENT=$(tar -tvzf "$TARBALL" | awk '$NF ~ /\/\.git\/?$/ {print $1, $NF}')
if diff -r -x .git "$W"/cmp/srpm/* "$W"/cmp/tag/* > "$OUT/srpm-vs-tag.diff"; then
    echo "SOURCE MATCH: the SRPM tarball $(basename "$TARBALL") has exactly the files of git archive $SOURCE_TAG" \
        "(apart from an extra .git entry: ${GITENT:-none})"
else
    echo "SOURCE DIFFERS: see srpm-vs-tag.diff ($(wc -l < "$OUT/srpm-vs-tag.diff") lines)"
    head -40 "$OUT/srpm-vs-tag.diff"
fi | tee "$OUT/source-check.txt"
sed -n '/^%build/,/^%install/p' "$SPEC_SRC" | tee "$OUT/spec-build-section.txt"
SDE=$(rpm -qp --qf '%{BUILDTIME}' "/rpms/$NAME-$VR.x86_64.rpm")
RPMBUILD_REPRO=(--define '_buildhost reproducible' --define 'source_date_epoch_from_changelog 1'
    --define 'use_source_date_epoch_as_buildtime 1' --define 'clamp_mtime_to_source_date_epoch 1')
echo "reproducible-build settings of the shipped RPM: BUILDHOST=reproducible, BUILDTIME=$SDE (changelog date);" \
    "rpmbuild ${RPMBUILD_REPRO[*]}" | tee -a "$OUT/source-check.txt"

step "build dependencies (dnf builddep of the SRPM and of its spec, Fedora 41 archive + Qubes dom0)"
"${DNF[@]}" builddep "/rpms/$NAME-$VR.src.rpm"
"${DNF[@]}" builddep "$SPEC_SRC"
rpm -qa --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\n' | sort > "$OUT/buildroot-packages.txt"
for p in gcc binutils glibc redhat-rpm-config annobin-plugin-gcc xen-devel xen-libs qubes-libvchan-xen-devel \
    qubes-libvchan-xen qubes-gui-common-devel qubes-db-devel qubes-utils-devel libconfig-devel libnotify-devel; do
    rpm -q "$p" || true
done | tee "$OUT/build-env.txt"

step "patch: $(basename "$PATCH") sha256 $(sha256sum < "$PATCH" | cut -c1-64)"
mk_tree() {
    rm -rf "$1"
    mkdir -p "$1"
    tar -xf "/src/git-$SOURCE_TAG.tar" -C "$1" --strip-components=1
}
mk_tree "$W/t-after"
(cd "$W/t-after" && git apply --check -v "$PATCH" && patch -p1 --fuzz=0 --no-backup-if-mismatch < "$PATCH") 2>&1 |
    tee "$OUT/logs/patch-apply.log"
echo "RESULT: applies to $SOURCE_TAG with git apply --check and patch --fuzz=0" | tee -a "$OUT/logs/patch-apply.log"

build_arm() {
    local arm=$1 patch=${2:-} top="$W/rpmbuild-$1" spec rpm dbg
    rm -rf "$top"
    mkdir -p "$top/SOURCES" "$top/SPECS"
    cp "$TARBALL" "$top/SOURCES/"
    spec="$top/SPECS/$(basename "$SPEC_SRC")"
    cp "$SPEC_SRC" "$spec"
    if [ -n "$patch" ]; then
        cp "$patch" "$top/SOURCES/"
        sed -i -E "s|^(Source0:.*)$|\1\nPatch0: $(basename "$patch")|" "$spec"
        sed -i -E 's|^%setup -q$|%setup -q\n%patch -P0 -p1|' "$spec"
        grep -q '^%patch -P0 -p1$' "$spec" || die "could not add the patch to $spec"
    fi
    diff -u "$SPEC_SRC" "$spec" > "$OUT/logs/spec-$arm.diff" || true
    step "rpmbuild -ba, $arm (spec changes: logs/spec-$arm.diff)"
    if ! rpmbuild -ba --define "_topdir $top" "${RPMBUILD_REPRO[@]}" "$spec" > "$OUT/logs/rpmbuild-$arm.log" 2>&1; then
        tail -40 "$OUT/logs/rpmbuild-$arm.log"
        die "rpmbuild $arm failed"
    fi
    echo "$arm: rpmbuild ok; compiler warnings in the log: $(grep -c -E 'warning: .*\[-W' "$OUT/logs/rpmbuild-$arm.log" || true)"
    grep -E '(^| )gcc .*-c -o (\.\./gui-common/)?txrx-vchan\.o' "$OUT/logs/rpmbuild-$arm.log" | head -1 > "$OUT/logs/txrx-vchan-cc-$arm.txt" || true
    rpm=$(ls "$top/RPMS/x86_64/$NAME-$VR.x86_64.rpm")
    dbg=$(ls "$top/RPMS/x86_64/$NAME-debuginfo-$VR.x86_64.rpm")
    rm -rf "$W/x-$arm" && mkdir -p "$W/x-$arm"
    unrpm "$rpm" "$W/x-$arm" ./usr/bin/qubes-guid
    unrpm "$dbg" "$W/x-$arm"
    cp "$W/x-$arm/usr/bin/qubes-guid" "$OUT/$arm/qubes-guid.unmarked"
    cp "$(find "$W/x-$arm/usr/lib/debug" -name 'qubes-guid-*.debug' | head -1)" "$OUT/$arm/qubes-guid.debug"
    (cd "$top/RPMS" && find . -name '*.rpm' -printf '%f\n' | sort) > "$OUT/logs/rpms-built-$arm.txt"
    eu-unstrip -o "$W/$arm.full" "$OUT/$arm/qubes-guid.unmarked" "$OUT/$arm/qubes-guid.debug"
}
build_arm stock
build_arm patched "$PATCH"

step "model test (gui-common/tests of the patch, make -C gui-common check) with $CC_HERE"
mk_tree "$W/t-before"
(
    cd "$W/t-before"
    patch -p1 --fuzz=0 --no-backup-if-mismatch < "$PATCH" > /dev/null
    tar -xf "/src/git-$SOURCE_TAG.tar" --strip-components=1 \
        "qubes-gui-daemon-$VER/gui-common/txrx-vchan.c" "qubes-gui-daemon-$VER/gui-daemon/Makefile"
)
diff -rq "$W/cmp/tag/qubes-gui-daemon-$VER" "$W/t-before" | tee "$OUT/logs/model-before-tree.txt" || true
model() {
    local label=$1 dir=$2 sanitize=$3 t rc
    make -C "$dir/gui-common" clean > /dev/null
    make -C "$dir/gui-common" tests/test-txrx-vchan-xen tests/test-txrx-vchan-socket SANITIZE="$sanitize" \
        > "$OUT/logs/model-$label.build.log" 2>&1 || { tail -20 "$OUT/logs/model-$label.build.log"; die "model test build $label failed"; }
    for t in xen socket; do
        rc=0
        (cd "$dir/gui-common" && ASAN_OPTIONS=${ASAN_OPTIONS:-} ./tests/test-txrx-vchan-$t) > "$OUT/logs/model-$label-$t.log" 2>&1 || rc=$?
        echo "MODEL $label $t: exit $rc; $(grep -c '^ok:' "$OUT/logs/model-$label-$t.log" || true) ok," \
            "$(grep -c '^FAIL' "$OUT/logs/model-$label-$t.log" || true) FAIL, $(grep -c 'runtime error' "$OUT/logs/model-$label-$t.log" || true) runtime errors"
        grep -E '^(  [0-9]+ messages|  seed|FAIL|all tests passed|[0-9]+ check)|runtime error|LeakSanitizer' \
            "$OUT/logs/model-$label-$t.log" | sed 's/^/    /'
    done
}
STRICT="-fsanitize=address,undefined -fno-sanitize-recover=all"
RECOVER="-fsanitize=address,undefined"
{
    echo "# compiler: $CC_HERE; warnings are errors (-Wall -Wextra -Werror -Werror=missing-prototypes)"
    echo "# before = $SOURCE_TAG + the patch's test files and gui-common/Makefile only; after = $SOURCE_TAG + the whole patch"
    model before-strict "$W/t-before" "$STRICT"
    model before-recover "$W/t-before" "$RECOVER"
    model after-strict "$W/t-after" "$STRICT"
} | tee "$OUT/model-test.txt"

step "compare builds"
norm() {
    objdump -d --no-show-raw-insn "$1" | sed -E 's/^ *[0-9a-f]+:\s*//; s/[0-9a-f]{3,}( <[^>]*>)?/ADDR/g' | grep -v -E '^$|file format'
}
secs() { readelf -SW "$1" | sed -n 's/^ *\[ *[0-9]*\] \([^ ]*\) *[A-Z_]* *[0-9a-f]* *[0-9a-f]* \([0-9a-f]*\).*/\1 \2/p'; }
{
    D=$OUT/distro/qubes-guid
    S=$OUT/stock/qubes-guid.unmarked
    P=$OUT/patched/qubes-guid.unmarked
    echo "== sha256"
    sha256sum "$D" "$S" "$P" | sed "s|$OUT/||"
    echo "== shipped vs stock rebuild"
    if cmp -s "$D" "$S"; then
        echo "BYTE-IDENTICAL: the stock rebuild is the shipped /usr/bin/qubes-guid, byte for byte"
    else
        echo "NOT byte-identical: first difference at $(cmp "$D" "$S" | sed 's/.*byte //')"
    fi
    for f in "$OUT/distro/qubes-guid.debug" "$OUT/stock/qubes-guid.debug"; do
        echo "DW_AT_producer ${f#"$OUT"/}: $(producers "$f" | sed 's/^ *//' | tr '\n' ';' | cut -c1-400)"
    done
    echo "build-id: shipped $(readelf -n "$D" | sed -n 's/.*Build ID: //p'), stock $(readelf -n "$S" | sed -n 's/.*Build ID: //p'), patched $(readelf -n "$P" | sed -n 's/.*Build ID: //p')"
    if diff <(secs "$D") <(secs "$S") > "$W/d"; then echo "section names and sizes identical"; else echo "section differences:"; cat "$W/d"; fi
    for f in "$D" "$S" "$P"; do
        objcopy -O binary --only-section=.text "$f" "$W/text.$(basename "$(dirname "$f")")"
    done
    if cmp -s "$W/text.distro" "$W/text.stock"; then echo ".text bytes identical"; else echo ".text bytes differ"; fi
    python3 /kit/kit/dom0/elfinfo.py loaddiff "$D" "$S"
    fnsizes() { nm -S --defined-only "$1" | awk 'NF==4 && $3 ~ /[tT]/ {print $4, strtonum("0x"$2)}' | sort; }
    fnsizes "$OUT/distro/qubes-guid.debug" > "$W/fn.distro"
    fnsizes "$OUT/stock/qubes-guid.debug" > "$W/fn.stock"
    echo "functions with the same size (symbols from both debuginfos): $(comm -12 "$W/fn.distro" "$W/fn.stock" | wc -l) of $(wc -l < "$W/fn.distro");" \
        "differing: $(comm -3 "$W/fn.distro" "$W/fn.stock" | awk '{print $1}' | sort -u | tr '\n' ' ')"
    norm "$D" > "$W/norm.distro"
    norm "$S" > "$W/norm.stock"
    echo "masked disassembly (addresses and 3+ digit hex masked): $(wc -l < "$W/norm.distro") vs $(wc -l < "$W/norm.stock") lines," \
        "$(diff "$W/norm.distro" "$W/norm.stock" | grep -c '^[<>]' || true) differing"
    diff <(nm -D "$D" | awk '{print $NF}' | sort) <(nm -D "$S" | awk '{print $NF}' | sort) > /dev/null &&
        echo "dynamic symbols identical" || echo "dynamic symbols differ"
    diff <(readelf -d "$D" | grep NEEDED) <(readelf -d "$S" | grep NEEDED) > /dev/null &&
        echo "DT_NEEDED identical: $(readelf -d "$D" | sed -n 's/.*Shared library: \[\(.*\)\]/\1/p' | tr '\n' ' ')" || echo "DT_NEEDED differ"
    echo "== stock rebuild vs patched rebuild"
    { diff <(nm -D --undefined-only "$S" | awk '{print $NF}' | sort) <(nm -D --undefined-only "$P" | awk '{print $NF}' | sort) || true; } |
        sed -n 's/^</  only stock imports:/p; s/^>/  only patched imports:/p'
    echo "functions whose size differs (symbols from the debuginfo):"
    join -j1 <(nm -S --defined-only "$OUT/stock/qubes-guid.debug" | awk 'NF==4 && $3 ~ /[tT]/ {print $4, strtonum("0x"$2)}' | sort) \
        <(nm -S --defined-only "$OUT/patched/qubes-guid.debug" | awk 'NF==4 && $3 ~ /[tT]/ {print $4, strtonum("0x"$2)}' | sort) |
        awk '$2 != $3 {print "  " $1 ": " $2 " -> " $3 " bytes"; n++} END {print "  (" n+0 " function(s) differ)"}'
    for v in stock patched; do
        echo "calls into libvchan in the $v build: $(objdump -d "$W/$v.full" | { grep -o -E 'call .*<libvchan_[a-z_]*@plt>' || true; } | sed -E 's/.*<(libvchan_[a-z_]*)@plt>/\1/' | sort | uniq -c | tr -s ' ' | tr '\n' ';')"
    done
} 2>&1 | tee "$OUT/compare.txt"

step "arm markers (appended after the ELF image; the loaded bytes stay identical)"
for arm in stock patched; do
    u=$OUT/$arm/qubes-guid.unmarked
    m=$OUT/$arm/qubes-guid
    {
        printf '\nPERF2GUID-MARKER-BEGIN\n'
        printf 'PERF2GUID-ARM=%s\n' "$arm"
        printf 'PERF2GUID-BUILD=rpmbuild of the %s-%s SRPM (%s %s)\n' "$NAME" "$VR" "$SOURCE_TAG" "$SOURCE_COMMIT"
        printf 'PERF2GUID-PATCH=%s\n' "$([ "$arm" = patched ] && echo "$(basename "$PATCH") $(sha256sum < "$PATCH" | cut -c1-64)" || echo none)"
        printf 'PERF2GUID-UNMARKED-SHA256=%s\n' "$(sha256sum < "$u" | cut -c1-64)"
        printf 'PERF2GUID-MARKER-END\n'
    } > "$W/marker-$arm"
    cat "$u" "$W/marker-$arm" > "$m"
    chmod 0755 "$m"
    cmp -n "$(stat -c %s "$u")" "$u" "$m"
    echo "$arm: marked binary = unmarked binary ($(stat -c %s "$u") bytes, identical prefix) + $(stat -c %s "$W/marker-$arm") marker bytes;" \
        "grep finds: $(grep -a -o 'PERF2GUID-ARM=[a-z]*' "$m" | tr '\n' ' ')"
done | tee "$OUT/markers.txt"
for f in "$OUT/distro/qubes-guid" "$OUT/stock/qubes-guid" "$OUT/patched/qubes-guid"; do
    rc=0
    "$f" --help > "$W/help.txt" 2>&1 || rc=$?
    echo "SMOKE ${f#"$OUT"/}: --help exit $rc, first line: $(head -1 "$W/help.txt"); unresolved libraries: $(ldd "$f" | grep -c 'not found' || true)"
done | tee "$OUT/smoke.txt"

step "dom0 kernel config (uprobes) and vchan libraries (offsets for the kit's uprobes)"
rm -rf "$W/dl" && mkdir -p "$W/dl"
dnf download -q --destdir "$W/dl" "kernel-devel-$KERNEL_VR.x86_64" "xen-libs-$XEN_LIBS_VR.x86_64" qubes-libvchan-xen.x86_64
for r in "$W"/dl/*.rpm; do echo "$(basename "$r"): $(rpmkeys -K "$r" 2>&1 | sed 's/^[^:]*: //')"; done | tee "$OUT/libs/downloads.txt"
for r in "$W"/dl/*.rpm; do unrpm "$r" "$W/dl"; done
{ grep -E '^CONFIG_(UPROBES|UPROBE_EVENTS|FTRACE|TRACING|DYNAMIC_EVENTS|PROBE_EVENTS_BTF_ARGS)=' \
    "$W/dl/usr/src/kernels/$KERNEL_VR.x86_64/.config" || echo "no uprobe/tracing CONFIG lines set"; } | tee "$OUT/libs/kernel-$KERNEL_VR-tracing-config.txt"
LVS=("$W"/dl/usr/lib64/libvchan-xen.so*)
LXS=("$W"/dl/usr/lib64/libxenvchan.so*)
LV=$(readlink -f "${LVS[0]}")
LX=$(readlink -f "${LXS[0]}")
{
    for lib in "$LV" "$LX"; do
        echo "== $(basename "$lib") sha256 $(sha256sum < "$lib" | cut -c1-64)"
    done
    echo "== elfinfo.py symoff (the kit's method)"
    python3 /kit/kit/dom0/elfinfo.py symoff "$LV" libvchan_write libvchan_buffer_space libvchan_set_blocking libvchan_wait libvchan_data_ready libvchan_is_open || echo "SYMOFF: a symbol is missing in $LV"
    python3 /kit/kit/dom0/elfinfo.py symoff "$LX" libxenvchan_write libxenvchan_buffer_space libxenvchan_wait || echo "SYMOFF: a symbol is missing in $LX"
    echo "== cross-check with binutils (nm -D value, readelf LOAD segments)"
    for lib in "$LV" "$LX"; do
        readelf -lW "$lib" | awk '$1 == "LOAD" {print $2, $3, $5}' > "$W/loads"
        nm -D --defined-only "$lib" | awk '$2 ~ /[Tt]/ {print $3, $1}' | { grep -E '^(libvchan_(write|buffer_space|set_blocking|wait|data_ready|is_open)|libxenvchan_(write|buffer_space|wait))(@| |$)' || true; } |
            while read -r sym val; do
                awk -v s="${sym%%@*}" -v v="$((16#$val))" '{off=strtonum($1); va=strtonum($2); fs=strtonum($3); if (v >= va && v < va + fs) {printf "%s 0x%x\n", s, v - va + off; exit}}' "$W/loads"
            done
    done
} 2>&1 | tee "$OUT/libs/uprobe-offsets.txt"
cp "$LV" "$LX" "$OUT/libs/"

step "checksums"
(cd "$OUT" && sha256sum distro/qubes-guid distro/qubes-guid.debug stock/qubes-guid.unmarked stock/qubes-guid \
    patched/qubes-guid.unmarked patched/qubes-guid stock/qubes-guid.debug patched/qubes-guid.debug > SHA256SUMS)
cat "$OUT/SHA256SUMS"
step "done"
