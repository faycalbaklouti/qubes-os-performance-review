#!/bin/bash
# usage: build.sh <repo> <git-ref> <tag> <spec.in> <tarball-name> <image>
# Builds the package from its own rpm_spec/*.spec.in with rpmbuild in a Fedora 41 container
# (dist .fc41, as dom0 of Qubes OS 4.3), from `git archive` of the exact commit.
set -euo pipefail
L=/srv/qubes-lab/runs/completion-20261212/PX2
R=/srv/qubes-lab/repos/$1; REF=$2; TAG=$3; SPEC=$4; TN=$5; IMG=$6
VER=$(git -C $R show $REF:version)
W=$L/build/work-$TAG; rm -rf $W; mkdir -p $W/SOURCES $W/SPECS $L/rpms/$TAG
git -C $R archive --prefix=$TN-$VER/ -o $W/SOURCES/$TN-$VER.tar.gz $REF
git -C $R show $REF:$SPEC | sed -e "s/@VERSION@/$VER/" -e "s/@REL@/1/" -e "s/@BACKEND_VMM@/xen/" -e "s/^Release:.*/Release:\t1.$TAG%{?dist}/" -e "s/@CHANGELOG@//" > $W/SPECS/x.spec
echo "$1 $REF $(git -C $R rev-parse $REF^{commit})" > $L/rpms/$TAG/SOURCE_COMMIT
nice -n 19 podman run --rm -v $W:/root/rpmbuild:Z $IMG rpmbuild -bb -D "dist .fc41" /root/rpmbuild/SPECS/x.spec > $L/rpms/$TAG/build.log 2>&1 || { tail -30 $L/rpms/$TAG/build.log; exit 1; }
find $W/RPMS -name "*.rpm" -exec cp {} $L/rpms/$TAG/ \;
rm -rf $W
(cd $L/rpms/$TAG && sha256sum *.rpm > SHA256SUMS && cat SOURCE_COMMIT SHA256SUMS)
