#!/bin/bash
# Functional check + small microbenchmark of qvm-template's rpm2archive|tar
# pipelines, upstream (git main) vs perf/maintenance, using the real
# extract_rpm() and the real import_root_img() pipeline commands.
# Synthetic template-shaped RPM, root.img 224 MiB (160 MiB of real ELF
# library bytes + holes), split in 64 MiB parts. Everything is deleted at the end.
set -euo pipefail
BASE=/srv/qubes-lab/runs/perf-broad-20261208/impl/maintenance
W=$BASE/bench/tpl
CAC=$BASE/qubes-core-admin-client
PY=$BASE/venv/bin/python
CPU=${CPU:-5}
rm -rf "$W"
mkdir -p "$W"/{top/SPECS,top/BUILD,top/RPMS,top/SOURCES,top/BUILDROOT,staging,up,fix}
trap 'rm -rf "$W"; git -C "$CAC" worktree remove --force "$W/upstream-tree" 2>/dev/null || true' EXIT
git -C "$CAC" worktree add -q --detach "$W/upstream-tree" origin/main

# root.img: 32 MiB hole, 160 MiB of library bytes, 32 MiB hole
truncate -s 224M "$W/staging/root.img"
{ tar -cf - -C /usr/lib/x86_64-linux-gnu . 2>/dev/null || true; } | head -c 160M |
    dd of="$W/staging/root.img" bs=1M seek=32 conv=notrunc,sparse status=none
sha256sum "$W/staging/root.img" | cut -d' ' -f1 > "$W/root.sha256"
(cd "$W/staging" && tar --sparse -cf - root.img | split -d -b 64M - root.img.part.)
rm "$W/staging/root.img"
name=pbtest
cat > "$W/top/SPECS/t.spec" <<EOF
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
mv $W/staging/root.img.part.* %{buildroot}/var/lib/qubes/vm-templates/$name/
echo 'test' > %{buildroot}/var/lib/qubes/vm-templates/$name/template.conf
%files
/var/lib/qubes/vm-templates/$name
EOF
rpmbuild -bb --quiet --define "_topdir $W/top" "$W/top/SPECS/t.spec" >/dev/null 2>&1
RPM=$(ls "$W"/top/RPMS/noarch/*.rpm)
echo "rpm: $(stat -c %s "$RPM") bytes, parts: $(rpm -qlp "$RPM" 2>/dev/null | grep -c part)"
echo "archive size (plain tar): $(rpm2archive -n - < "$RPM" | wc -c) bytes"

tree_sum() {
    (cd "$1" && find . -printf '%y %p %s %l\n' | sort &&
        find . -type f -print0 | sort -z | xargs -0 sha256sum)
}
for v in up fix; do
    tree=$CAC
    [ $v = up ] && tree=$W/upstream-tree
    /usr/bin/time -f "$v extract_rpm(): wall=%e s user=%U s sys=%S s" \
        taskset -c "$CPU" env PYTHONPATH="$tree" "$PY" -c \
        "import sys, qubesadmin.tools.qvm_template as q; sys.exit(0 if q.extract_rpm('$name', '$RPM', '$W/$v') else 1)"
done
# the symlink target is the same RPM path in both trees
if diff <(tree_sum "$W/up") <(tree_sum "$W/fix") >/dev/null; then
    echo "extracted trees identical: YES ($(tree_sum "$W/fix" | grep -c '^[0-9a-f]\{64\}') files hashed)"
else
    echo "extracted trees identical: NO"; diff <(tree_sum "$W/up") <(tree_sum "$W/fix") | head
fi

# import_root_img() pipeline commands, as in qvm_template_postprocess.py
imp() {  # $1 = rpm2archive args, $2 = first tar mode
    rpm2archive $1 < "$RPM" | tar "$2" - --wildcards '*/root.img.part.*' | tar xSOf - | sha256sum | cut -d' ' -f1
}
for v in up fix; do
    if [ $v = up ]; then a="-"; m="xzSOf"; else a="-n -"; m="xSOf"; fi
    s=$( { /usr/bin/time -f "$v import pipeline (rpm2archive $a | tar $m | tar xSOf): wall=%e s user=%U s sys=%S s" \
        taskset -c "$CPU" bash -c "$(declare -f imp); RPM='$RPM'; imp '$a' '$m'" ; } 2>"$W/time.$v")
    cat "$W/time.$v"
    echo "$v root.img sha256 matches original: $([ "$s" = "$(cat "$W/root.sha256")" ] && echo YES || echo NO)"
done

# a corrupted payload is still rejected by rpm2archive with -n
cp "$RPM" "$W/bad.rpm"
size=$(stat -c %s "$W/bad.rpm")
printf '\xff' | dd of="$W/bad.rpm" bs=1 seek=$((size - 4096)) conv=notrunc status=none
set +e
rpm2archive - < "$W/bad.rpm" > /dev/null 2>"$W/err.up"; rc_up=$?
rpm2archive -n - < "$W/bad.rpm" > /dev/null 2>"$W/err.fix"; rc_fix=$?
set -e
echo "corrupted payload: rpm2archive - rc=$rc_up ($(head -c 120 "$W/err.up" | tr '\n' ' ')); rpm2archive -n - rc=$rc_fix ($(head -c 120 "$W/err.fix" | tr '\n' ' '))"
