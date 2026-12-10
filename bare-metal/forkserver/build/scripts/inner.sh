#!/bin/bash
# Fork-server measurement kit: the steps that run inside a
# registry.fedoraproject.org/fedora:44 container (rebuild.sh drives them).
#
#   inner.sh setup     install the tools, fetch the Qubes signing keys and check
#                      them against the Qubes Master Signing Key, add the Qubes
#                      R4.3 VM repos for fc44 (gpgcheck=1)
#   inner.sh versions  record what the three Qubes repos ship (logs/)
#   inner.sh build     clone the source tag and check its signature, apply the
#                      patch, rebuild the RPMs, extract the two files from the
#                      official RPM and write overlay/{stock,patched}
#
# OUT is the output directory (default /out). "build" also reads:
#   SOURCE_TAG         git tag to build, e.g. v4.3.21
#   BUILT_FOR_VERSION  version-release of the official qubes-gui-agent RPM that
#                      supplies overlay/stock, e.g. 4.3.21-1.fc44
#   PATCH              the patch to apply (git am)
#   SOURCE_COMMIT      optional: the commit SOURCE_TAG must point to
#   OFFICIAL_REPO      optional: repo id of the official RPM
#                      (default qubes-vm-r4.3-current-testing)
#   COMPARE_REFS       optional: git refs whose copies of the two files are
#                      compared with SOURCE_TAG (written to logs/checks.txt)
set -euo pipefail

OUT=${OUT:-/out}
LOGS=$OUT/logs
WORK=/work
GUI_GIT=https://github.com/QubesOS/qubes-gui-agent-linux
KEYS_URL=https://keys.qubes-os.org/keys
REPO_URL=https://yum.qubes-os.org/r4.3
REPOS="current current-testing security-testing"
RPM_KEY=/etc/pki/rpm-gpg/RPM-GPG-KEY-qubes-4.3-primary
# Qubes Master Signing Key fingerprint, as published on
# https://www.qubes-os.org/security/verifying-signatures/
MASTER_FPR=427F11FD0FAA4B080123F01CDDFA1A3E36879494
export GNUPGHOME=/root/qubes-gnupg

SRC_FILES=(appvm-scripts/usrbin/qubes-session
    appvm-scripts/etc/xdgautostart/qubes-qrexec-fork-server.desktop)
INST_FILES=(usr/bin/qubes-session
    etc/xdg/autostart/qubes-qrexec-fork-server.desktop)
MODES=(0755 0644)
PERMS=(-rwxr-xr-x -rw-r--r--)

run_logged() {
    local log=$1
    shift
    if ! "$@" >>"$log" 2>&1; then
        echo "FAILED: $* (see $log)" >&2
        tail -n 40 "$log" >&2
        exit 1
    fi
}

note() { echo "$*" | tee -a "$LOGS/checks.txt"; }

sum256() { sha256sum <"$1" | cut -d' ' -f1; }

extract_two() {
    local rpm_file=$1 dest=$2 x=$WORK/x i perms
    rm -rf "$x"
    mkdir -p "$x"
    (cd "$x" && rpm2cpio "$rpm_file" | cpio -idm --quiet "./${INST_FILES[0]}" "./${INST_FILES[1]}")
    for i in 0 1; do
        perms=$(rpm -qp --qf '[%{FILEMODES:perms} %{FILENAMES}\n]' "$rpm_file" |
            awk -v f="/${INST_FILES[$i]}" '$2 == f {print $1}')
        if [ "$perms" != "${PERMS[$i]}" ]; then
            echo "/${INST_FILES[$i]} has mode '$perms' in $rpm_file, expected ${PERMS[$i]}" >&2
            exit 1
        fi
        install -D -m "${MODES[$i]}" "$x/${INST_FILES[$i]}" "$dest/${INST_FILES[$i]}"
    done
}

# rpmbuild on Fedora runs brp-mangle-shebangs, which rewrites #!/bin/... to
# #!/usr/bin/... in installed files, so a packaged file may differ from git in
# its first line. Accept only that difference, reproduced with the real tool.
compare_with_source() {
    local ref=$1 i=$2 file=$3 label=$4 root=$WORK/mangle rc=0
    rm -rf "$root"
    mkdir -p "$root/${INST_FILES[$i]%/*}"
    git -C "$WORK/src" show "$ref:${SRC_FILES[$i]}" >"$root/${INST_FILES[$i]}"
    chmod "${MODES[$i]}" "$root/${INST_FILES[$i]}"
    if cmp -s "$root/${INST_FILES[$i]}" "$file"; then
        note "$label is byte-identical to $ref:${SRC_FILES[$i]}"
        return
    fi
    diff "$root/${INST_FILES[$i]}" "$file" >"$WORK/source.diff" || rc=$?
    [ "$rc" = 1 ]
    RPM_BUILD_ROOT=$root /usr/lib/rpm/redhat/brp-mangle-shebangs >>"$LOGS/checks.txt" 2>&1
    cmp "$root/${INST_FILES[$i]}" "$file"
    note "$label is NOT byte-identical to $ref:${SRC_FILES[$i]}; it is byte-identical to that file after brp-mangle-shebangs (run by rpmbuild). diff of git file vs $label:"
    tee -a "$LOGS/checks.txt" <"$WORK/source.diff"
}

setup() {
    mkdir -p "$LOGS" "$OUT/keys"
    run_logged "$LOGS/setup-dnf.log" dnf -y install --setopt=install_weak_deps=False \
        dnf5-plugins rpm-build rpmdevtools git-core gnupg2 cpio diffutils
    command -v curl >/dev/null
    {
        echo "container: $(. /etc/os-release && echo "$PRETTY_NAME")"
        rpm -q rpm dnf5 rpm-build git-core gnupg2
        echo "dist: $(rpm --eval '%{?dist}')"
    } >"$LOGS/tools.txt"

    # Keys: the master key is pinned by fingerprint; the release key must
    # carry a good certification by it.
    rm -rf "$GNUPGHOME"
    mkdir -m 700 "$GNUPGHOME"
    local k got rel_fpr sigs validity
    for k in qubes-master-signing-key qubes-release-4.3-signing-key qubes-developers-keys; do
        curl -fsS --proto '=https' -o "$OUT/keys/$k.asc" "$KEYS_URL/$k.asc"
    done
    gpg --batch -q --import "$OUT/keys/qubes-master-signing-key.asc"
    got=$(gpg --batch --with-colons --fingerprint "$MASTER_FPR" | awk -F: '$1 == "fpr" && !n++ {print $10}')
    if [ "$got" != "$MASTER_FPR" ]; then
        echo "master key fingerprint mismatch: '$got'" >&2
        exit 1
    fi
    echo "$MASTER_FPR:6:" | gpg --batch -q --import-ownertrust
    gpg --batch -q --import "$OUT/keys/qubes-release-4.3-signing-key.asc" "$OUT/keys/qubes-developers-keys.asc"
    gpg --batch -q --check-trustdb
    rel_fpr=$(gpg --batch --with-colons --import-options show-only --import \
        "$OUT/keys/qubes-release-4.3-signing-key.asc" | awk -F: '$1 == "fpr" && !n++ {print $10}')
    sigs=$(gpg --batch --with-colons --check-sigs "$rel_fpr")
    if ! awk -F: -v k="${MASTER_FPR: -16}" '$1 == "sig" && $2 == "!" && $5 == k {f = 1} END {exit !f}' <<<"$sigs"; then
        echo "release key $rel_fpr has no good certification by the master key" >&2
        exit 1
    fi
    validity=$(gpg --batch --with-colons --list-keys "$rel_fpr" | awk -F: '$1 == "pub" && !n++ {print $2}')
    case $validity in
        f | u) ;;
        *)
            echo "release key validity is '$validity', expected full" >&2
            exit 1
            ;;
    esac
    echo "$rel_fpr" >"$OUT/keys/release-4.3.fpr"
    {
        echo "== Qubes Master Signing Key (fingerprint pinned in inner.sh: $MASTER_FPR)"
        gpg --batch --fingerprint "$MASTER_FPR"
        echo "== Qubes OS Release 4.3 Signing Key $rel_fpr, signatures checked"
        gpg --batch --check-sigs "$rel_fpr"
        echo "== All imported keys, validity computed with the master key as the only trusted key"
        gpg --batch --list-keys --list-options show-uid-validity
    } >"$LOGS/keys.txt" 2>&1

    install -D -m 0644 "$OUT/keys/qubes-release-4.3-signing-key.asc" "$RPM_KEY"
    rpm --import "$RPM_KEY"
    local r url rg repofile=/etc/yum.repos.d/qubes-r4.3-vm.repo
    : >"$repofile"
    for r in $REPOS; do
        url=$REPO_URL/$r/vm/fc44
        # also check the repo metadata signature when the repo publishes one
        if curl -fsS --proto '=https' -o /dev/null "$url/repodata/repomd.xml.asc"; then rg=1; else rg=0; fi
        printf '%s\n' "[qubes-vm-r4.3-$r]" "name=Qubes OS R4.3 VM packages, $r, fc44" \
            "baseurl=$url" "gpgkey=file://$RPM_KEY" gpgcheck=1 "repo_gpgcheck=$rg" \
            enabled=0 metadata_expire=0 "" >>"$repofile"
    done
    cp "$repofile" "$LOGS/qubes-r4.3-vm.repo"
    echo "SETUP-OK release key $rel_fpr"
}

versions() {
    mkdir -p "$LOGS"
    local r f checked
    checked=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    echo "$checked" >"$LOGS/checked-at.txt"
    local qf='%{name} %{epoch}:%{version}-%{release}.%{arch} %{sourcerpm}\n'
    local sel='$3 ~ /^qubes-gui-agent-/ || $1 == "qubes-core-agent" || $1 == "qubes-core-qrexec"'
    {
        echo "# Checked at $checked UTC. Columns: name epoch:version-release.arch source-rpm"
        echo "# Packages built from the qubes-gui-agent sources, plus qubes-core-agent and qubes-core-qrexec"
        for r in $REPOS; do
            echo "## qubes-vm-r4.3-$r ($REPO_URL/$r/vm/fc44), every version in the repo"
            dnf -y -q --repo="qubes-vm-r4.3-$r" repoquery --qf "$qf" | awk "$sel" | sort -V
        done
    } >"$LOGS/repoquery.txt"
    {
        echo "# Checked at $checked UTC. Newest version per package. Columns: repo name epoch:version-release.arch source-rpm"
        for r in $REPOS; do
            dnf -y -q --repo="qubes-vm-r4.3-$r" repoquery --latest-limit=1 --qf "$qf" |
                awk "$sel" | sort | sed "s/^/qubes-vm-r4.3-$r /"
        done
    } >"$LOGS/repo-latest.txt"
    {
        echo "# Checked at $checked UTC. Packages that own the two patched files, from the repo file lists"
        for r in $REPOS; do
            for f in "${INST_FILES[@]}"; do
                echo "## qubes-vm-r4.3-$r /$f"
                dnf -y -q --repo="qubes-vm-r4.3-$r" --setopt=optional_metadata_types=filelists \
                    repoquery --qf '%{name} %{epoch}:%{version}-%{release}.%{arch}\n' --file "/$f"
            done
        done
    } >"$LOGS/file-owners.txt"
    cat "$LOGS/repo-latest.txt" "$LOGS/file-owners.txt"
    echo "VERSIONS-OK"
}

build() {
    : "${SOURCE_TAG:?}" "${BUILT_FOR_VERSION:?}" "${PATCH:?}"
    local official_repo=${OFFICIAL_REPO:-qubes-vm-r4.3-current-testing}
    local src=$WORK/src top=$WORK/rpmbuild i s ref f
    rm -rf "$OUT/rpms" "$OUT/official" "$OUT/overlay"
    rm -f "$LOGS"/{source,builddep,build,official-download}.log "$LOGS/rpm-K.txt" "$LOGS/checks.txt"
    mkdir -p "$LOGS" "$OUT/rpms" "$OUT/official" "$WORK"
    if [ "$(realpath "$PATCH")" != "$(realpath -m "$OUT/applied.patch")" ]; then
        cp "$PATCH" "$OUT/applied.patch"
    fi

    rm -rf "$src"
    run_logged "$LOGS/source.log" git clone --no-checkout "$GUI_GIT" "$src"
    cd "$src"
    local commit tagobj
    commit=$(git rev-parse --verify "refs/tags/$SOURCE_TAG^{commit}")
    tagobj=$(git rev-parse --verify "refs/tags/$SOURCE_TAG")
    if [ -n "${SOURCE_COMMIT:-}" ] && [ "$commit" != "$SOURCE_COMMIT" ]; then
        echo "tag $SOURCE_TAG points to $commit, expected $SOURCE_COMMIT" >&2
        exit 1
    fi
    run_logged "$LOGS/source.log" git checkout --detach "$commit"
    note "source: $GUI_GIT tag $SOURCE_TAG (tag object $tagobj) -> commit $commit"

    local tag_sig signer
    if git verify-tag --raw "$SOURCE_TAG" >"$LOGS/tag-verify.txt" 2>&1; then
        signer=$(awk '$2 == "VALIDSIG" {print $NF}' "$LOGS/tag-verify.txt")
        if grep -Eq '^\[GNUPG:\] TRUST_(FULLY|ULTIMATE)' "$LOGS/tag-verify.txt"; then
            tag_sig="verified: good signature by key $signer, which the Qubes Master Signing Key certifies"
        else
            tag_sig="good signature by key $signer, but that key is not certified by the Qubes Master Signing Key"
        fi
    elif grep -q '^\[GNUPG:\] BADSIG' "$LOGS/tag-verify.txt"; then
        echo "BAD signature on tag $SOURCE_TAG" >&2
        exit 1
    else
        tag_sig="not verified: $(head -n 1 "$LOGS/tag-verify.txt")"
    fi
    note "tag signature: $tag_sig"

    run_logged "$LOGS/source.log" git apply --check "$PATCH"
    run_logged "$LOGS/source.log" git -c user.name=perf2-build -c user.email=perf2-build@invalid am "$PATCH"
    note "patch: $(basename "$PATCH") sha256 $(sum256 "$PATCH") applied with git am -> $(git rev-parse HEAD)"

    for ref in ${COMPARE_REFS:-}; do
        git rev-parse -q --verify "$ref^{commit}" >/dev/null
        for f in "${SRC_FILES[@]}"; do
            if git diff --quiet "$commit" "$ref" -- "$f"; then
                note "same: $f at $SOURCE_TAG and $ref"
            else
                note "DIFFERENT: $f at $SOURCE_TAG and $ref"
            fi
        done
    done

    local ver
    ver=$(cat version)
    if [ "$ver" != "${BUILT_FOR_VERSION%-*}" ]; then
        echo "source version $ver does not match $BUILT_FOR_VERSION" >&2
        exit 1
    fi
    rm -rf "$top"
    mkdir -p "$top/SOURCES" "$top/SPECS"
    git archive --format=tar --prefix="qubes-gui-agent-$ver/" HEAD |
        gzip -n >"$top/SOURCES/qubes-gui-agent-$ver.tar.gz"
    printf '* %s perf2 measurement build <perf2-build@invalid> - %s\n- Unofficial rebuild of %s (%s) with %s; not an official Qubes OS package\n' \
        "$(git log -1 --format=%cd --date=format:'%a %b %d %Y' "$commit")" "$ver" \
        "$SOURCE_TAG" "$commit" "$(basename "$PATCH")" >"$WORK/changelog"
    for s in gui-agent gui-agent-vm; do
        sed -e "s/@VERSION@/$ver/g" \
            -e 's/^\(Release:[[:space:]]*[^%[:space:]]*\)\(%{?dist}\)/\1.perf2fork\2/' \
            -e "/@CHANGELOG@/{r $WORK/changelog" -e 'd}' \
            "rpm_spec/$s.spec.in" >"$top/SPECS/$s.spec"
        if grep -n '@[A-Z_]*@' "$top/SPECS/$s.spec"; then
            echo "unfilled placeholder in $s.spec" >&2
            exit 1
        fi
        if ! grep -q '^Release:.*\.perf2fork%{?dist}' "$top/SPECS/$s.spec"; then
            echo "could not add the .perf2fork release suffix to $s.spec" >&2
            exit 1
        fi
    done
    cp "$top/SPECS/gui-agent.spec" "$top/SPECS/gui-agent-vm.spec" "$LOGS/"
    run_logged "$LOGS/builddep.log" dnf -y builddep --repo=fedora --repo=updates \
        --repo=qubes-vm-r4.3-current "$top/SPECS/gui-agent.spec" "$top/SPECS/gui-agent-vm.spec"
    rpm -qa | sort >"$LOGS/buildroot-packages.txt"
    for s in gui-agent gui-agent-vm; do
        run_logged "$LOGS/build.log" rpmbuild -ba --define "_topdir $top" "$top/SPECS/$s.spec"
    done
    find "$top/RPMS" "$top/SRPMS" -name '*.rpm' -exec cp -t "$OUT/rpms/" {} +
    local built_rpm
    built_rpm=$(find "$OUT/rpms" -name "qubes-gui-agent-$ver-*.perf2fork.*.x86_64.rpm")
    if [ -z "$built_rpm" ] || [ "$(wc -l <<<"$built_rpm")" != 1 ]; then
        echo "expected one rebuilt qubes-gui-agent RPM, found: $built_rpm" >&2
        exit 1
    fi
    note "rebuilt: $(cd "$OUT/rpms" && ls | tr '\n' ' ')"

    local onevra=qubes-gui-agent-$BUILT_FOR_VERSION.x86_64 orpm rel_fpr files_pkg
    orpm=$OUT/official/$onevra.rpm
    run_logged "$LOGS/official-download.log" dnf -y --repo="$official_repo" download \
        --destdir="$OUT/official" "$onevra"
    rel_fpr=$(cat "$OUT/keys/release-4.3.fpr")
    : >"$LOGS/rpm-K.txt"
    run_logged "$LOGS/rpm-K.txt" rpm -Kv "$orpm"
    run_logged "$LOGS/rpm-K.txt" rpm -K "$orpm"
    if ! grep -q ': digests signatures OK$' "$LOGS/rpm-K.txt" || ! grep -qi "${rel_fpr: -8}" "$LOGS/rpm-K.txt"; then
        echo "official RPM is not signed by the release key $rel_fpr" >&2
        exit 1
    fi
    note "official: $(basename "$orpm") from $official_repo, rpm -K: digests signatures OK, key $rel_fpr"
    rpm -qlp "$orpm" >"$LOGS/official-filelist.txt"
    for i in 0 1; do
        if ! grep -Fxq "/${INST_FILES[$i]}" "$LOGS/official-filelist.txt"; then
            echo "/${INST_FILES[$i]} is not in $orpm" >&2
            exit 1
        fi
    done
    files_pkg=$(rpm -qp --qf '%{name}' "$orpm")
    note "owner: both files are in the binary package $files_pkg"
    extract_two "$orpm" "$OUT/overlay/stock"

    local p=$WORK/patched-tree
    rm -rf "$p"
    for i in 0 1; do
        install -D -m "${MODES[$i]}" "$OUT/overlay/stock/${INST_FILES[$i]}" "$p/${SRC_FILES[$i]}"
    done
    (cd "$p" && git apply --check "$PATCH" && git apply "$PATCH")
    for i in 0 1; do
        install -D -m "${MODES[$i]}" "$p/${SRC_FILES[$i]}" "$OUT/overlay/patched/${INST_FILES[$i]}"
    done

    extract_two "$built_rpm" "$WORK/built"
    local patched_head
    patched_head=$(git rev-parse HEAD)
    for i in 0 1; do
        compare_with_source "$SOURCE_TAG" "$i" "$OUT/overlay/stock/${INST_FILES[$i]}" "(i) stock /${INST_FILES[$i]}"
        cmp "$WORK/built/${INST_FILES[$i]}" "$OUT/overlay/patched/${INST_FILES[$i]}"
        note "(ii) patched /${INST_FILES[$i]} is byte-identical to the file in $(basename "$built_rpm")"
        compare_with_source "$patched_head" "$i" "$OUT/overlay/patched/${INST_FILES[$i]}" "(iii) patched /${INST_FILES[$i]}"
    done
    (cd "$OUT" && stat -c '%a %n' overlay/*/"${INST_FILES[0]}" overlay/*/"${INST_FILES[1]}" &&
        sha256sum overlay/*/"${INST_FILES[0]}" overlay/*/"${INST_FILES[1]}") | tee -a "$LOGS/checks.txt"

    {
        echo "SOURCE_TAG=\"$SOURCE_TAG\""
        echo "SOURCE_COMMIT=\"$commit\""
        echo "SOURCE_TAG_SIGNATURE=\"$tag_sig\""
        echo "BUILT_FOR_VERSION=\"$BUILT_FOR_VERSION\""
        echo "FILES_PKG=\"$files_pkg\""
        echo "BUILT_RPM=\"$(basename "$built_rpm")\""
        echo "STOCK_QUBES_SESSION_SHA256=\"$(sum256 "$OUT/overlay/stock/${INST_FILES[0]}")\""
        echo "STOCK_DESKTOP_SHA256=\"$(sum256 "$OUT/overlay/stock/${INST_FILES[1]}")\""
        echo "PATCHED_QUBES_SESSION_SHA256=\"$(sum256 "$OUT/overlay/patched/${INST_FILES[0]}")\""
        echo "PATCHED_DESKTOP_SHA256=\"$(sum256 "$OUT/overlay/patched/${INST_FILES[1]}")\""
    } >"$OUT/build-info.env"
    echo "BUILD-OK"
}

case ${1:-} in
    setup | versions | build) "$1" ;;
    *)
        echo "usage: $0 setup|versions|build" >&2
        exit 2
        ;;
esac
