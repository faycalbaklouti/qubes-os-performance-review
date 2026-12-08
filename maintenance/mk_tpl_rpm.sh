#!/bin/bash
# Build a template-like RPM (same layout as qubes-template-* packages:
# /var/lib/qubes/vm-templates/<name>/root.img.part.NN = split sparse tar of
# root.img) from a filesystem image, to benchmark qvm-template's
# rpm2archive | tar pipelines. Payload: zstd (level 3 here to keep the build
# short; upstream templates use zstd -19, which decompresses as fast).
set -euo pipefail
img=$1      # filesystem image to package as root.img
top=$2      # rpmbuild topdir (scratch)
name=pbtest
rm -rf "$top"
mkdir -p "$top"/{SPECS,BUILD,RPMS,SOURCES,BUILDROOT,staging}
cp --sparse=always "$img" "$top/staging/root.img"
(cd "$top/staging" && tar --sparse -cf - root.img | split -d -b 512M - root.img.part.)
rm "$top/staging/root.img"
cat > "$top/SPECS/t.spec" <<EOF
Name: qubes-template-$name
Version: 4.3.0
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
mkdir -p %{buildroot}/var/lib/qubes/vm-templates/$name
mv $top/staging/root.img.part.* %{buildroot}/var/lib/qubes/vm-templates/$name/
echo 'test' > %{buildroot}/var/lib/qubes/vm-templates/$name/template.conf
%files
/var/lib/qubes/vm-templates/$name
EOF
rpmbuild -bb --quiet --define "_topdir $top" "$top/SPECS/t.spec" >/dev/null 2>&1
ls -l "$top"/RPMS/noarch/*.rpm
