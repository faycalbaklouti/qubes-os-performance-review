#!/bin/bash
# Does rpm2archive (with or without -n) notice a corrupted payload byte?
# Small throwaway RPM, deleted at the end.
set -euo pipefail
W=/srv/qubes-lab/runs/perf-broad-20261208/impl/maintenance/bench/corrupt
rm -rf "$W"
mkdir -p "$W"/{top/SPECS,top/BUILD,top/RPMS,top/SOURCES,top/BUILDROOT,staging}
trap 'rm -rf "$W"' EXIT
{ tar -cf - -C /usr/lib/x86_64-linux-gnu . 2>/dev/null || true; } | head -c 8M > "$W/staging/data.bin"
cat > "$W/top/SPECS/t.spec" <<EOF
Name: pbcorrupt
Version: 1
Release: 1
Summary: test
License: GPL
BuildArch: noarch
%define _binary_payload w3.zstdio
%define __os_install_post %{nil}
%define _build_id_links none
%description
test
%install
mkdir -p %{buildroot}/opt/pb
cp $W/staging/data.bin %{buildroot}/opt/pb/
%files
/opt/pb
EOF
rpmbuild -bb --quiet --define "_topdir $W/top" "$W/top/SPECS/t.spec" >/dev/null 2>&1
RPM=$(ls "$W"/top/RPMS/noarch/*.rpm)
size=$(stat -c %s "$RPM")
good=$(rpm2archive -n - < "$RPM" | tar xOf - | sha256sum | cut -c1-16)
echo "rpm $size bytes; good content sha256 $good"
for off in $((size - 4096)) $((size - 1000000)) $((size / 2)); do
    cp "$RPM" "$W/bad.rpm"
    b=$(od -An -tu1 -j "$off" -N1 "$W/bad.rpm" | tr -d ' ')
    printf "\\x$(printf %02x $((b ^ 0x55)))" | dd of="$W/bad.rpm" bs=1 seek="$off" conv=notrunc status=none
    for a in "-" "-n -"; do
        set +e
        rpm2archive $a < "$W/bad.rpm" > "$W/out" 2>"$W/err"; rc=$?
        set -e
        if [ "$a" = "-" ]; then c=$(zcat "$W/out" 2>/dev/null | tar xOf - 2>/dev/null | sha256sum | cut -c1-16)
        else c=$(tar xOf - < "$W/out" 2>/dev/null | sha256sum | cut -c1-16); fi
        echo "offset $off, rpm2archive $a: rc=$rc content=$c $( [ "$c" = "$good" ] && echo same || echo DIFFERENT) err=$(head -c 100 "$W/err" | tr '\n' ' ')"
    done
done
# what qvm-template checks before extraction (verify_rpm runs this with the repo key)
set +e
rpmkeys --define='_pkgverify_level digest' --checksig - < "$W/bad.rpm"; echo "rpmkeys --checksig (digest level) rc=$?"
rpmkeys --define='_pkgverify_level digest' --checksig - < "$RPM"; echo "rpmkeys --checksig (digest level) on the good rpm rc=$?"
