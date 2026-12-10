#!/usr/bin/env bash
# Usage: fetch-sources.sh <kernel|kernel-latest> <version-release>
#   e.g. fetch-sources.sh kernel 6.18.66-1.qubes.fc41
# Host side (no container needed): downloads the Qubes kernel-devel and
# kernel-modules RPMs (sha256 checked against the repo metadata), the kernel.org tarball
# (GPG-checked with the kernel.org keys shipped in qubes-linux-kernel at the
# matching tag), and writes build/work/<uname -r>/src-{stock,patched}/.
set -euo pipefail

KIT=$(cd "$(dirname "$0")/.." && pwd)
flavor=${1:?flavor: kernel or kernel-latest}
vr=${2:?version-release, e.g. 6.18.66-1.qubes.fc41}
case $flavor in kernel | kernel-latest) ;; *) echo "bad flavor $flavor" >&2; exit 2 ;; esac
case $vr in *.qubes.fc41) ;; *) vr=$vr.qubes.fc41 ;; esac

upstream=${vr%%-*}
rel=${vr#*-}
rel=${rel%%.*}
kver=$vr.x86_64
tag=v$upstream-$rel
[ "$flavor" = kernel-latest ] && tag=$tag-latest
major=${upstream%%.*}

CACHE=$KIT/build/cache
W=$KIT/build/work/$kver
META=$KIT/versions/repo-kernels-dom0-fc41.json
rm -rf "$W/rpms"
mkdir -p "$CACHE/rpms" "$CACHE/tarballs" "$W/rpms" "$KIT/build/keys"

log() { printf '[fetch %s] %s\n' "$kver" "$*"; }

[ -s "$META" ] && grep -q '"kernel-modules"' "$META" && grep -q "\"$vr\"" "$META" ||
	python3 "$KIT/versions/query-repo-kernels.py" --sub dom0/fc41 --json "$META" >/dev/null

rpm_entry() {
	python3 - "$META" "$1" "$vr" <<'EOF'
import json, sys
meta, name, vr = sys.argv[1:]
for repo in ("current", "current-testing", "security-testing"):
    for p in json.load(open(meta))["repos"][repo]["packages"]:
        if p["name"] == name and p["vr"] == vr and p["arch"] == "x86_64":
            print(p["location"], p["checksum_type"], p["checksum"], repo)
            sys.exit(0)
sys.exit(f"{name}-{vr} not found in {meta}")
EOF
}

for name in "$flavor-devel" "$flavor-modules"; do
	read -r url ctype csum repo < <(rpm_entry "$name")
	[ "$ctype" = sha256 ] || { echo "unexpected checksum type $ctype" >&2; exit 1; }
	f=$CACHE/rpms/${url##*/}
	if ! echo "$csum  $f" | sha256sum -c --quiet >/dev/null 2>&1; then
		log "downloading $name from $repo"
		curl -fsSL --retry 3 -o "$f.part" "$url"
		mv "$f.part" "$f"
	fi
	echo "$csum  $f" | sha256sum -c --quiet
	ln -sfr "$f" "$W/rpms/"
	log "ok $name ($repo) sha256 $csum"
done

QLK=$CACHE/qubes-linux-kernel.git
[ -d "$QLK" ] || git clone -q --bare --filter=blob:none https://github.com/QubesOS/qubes-linux-kernel.git "$QLK"
git --git-dir="$QLK" fetch -q --tags origin
rm -rf "$W/qlk"
mkdir -p "$W/qlk"
git --git-dir="$QLK" archive "$tag" | tar -x -C "$W/qlk"
git --git-dir="$QLK" rev-parse "$tag^{commit}" > "$W/qlk.commit"
log "qubes-linux-kernel $tag = $(cat "$W/qlk.commit")"
[ "$(cat "$W/qlk/version")" = "$upstream" ] || { echo "tag $tag has version $(cat "$W/qlk/version")" >&2; exit 1; }

tb=$CACHE/tarballs/linux-$upstream.tar.xz
if [ ! -s "$tb.verified" ]; then
	log "downloading linux-$upstream.tar.xz"
	curl -fsSL --retry 3 -o "$tb" "https://cdn.kernel.org/pub/linux/kernel/v$major.x/linux-$upstream.tar.xz"
	curl -fsSL --retry 3 -o "$CACHE/tarballs/linux-$upstream.tar.sign" "https://cdn.kernel.org/pub/linux/kernel/v$major.x/linux-$upstream.tar.sign"
	gh=$(mktemp -d)
	cat "$W"/qlk/kernel.org-*-key.asc | gpg --homedir "$gh" --batch --quiet --dearmor > "$gh/kernel.org.gpg"
	xz -dc "$tb" | gpgv --keyring "$gh/kernel.org.gpg" "$CACHE/tarballs/linux-$upstream.tar.sign" - 2>&1 |
		tee "$tb.verified.tmp"
	rm -rf "$gh"
	mv "$tb.verified.tmp" "$tb.verified"
fi
log "tarball signature: $(grep -m1 -o 'Good signature from "[^"]*"' "$tb.verified")"

rm -rf "$W/tree" "$W/src-stock" "$W/src-p1" "$W/src-patched" "$W/apply-series.log" "$W/apply-p1.log"
mkdir -p "$W/tree"
tar -xJf "$tb" -C "$W/tree" --strip-components=1 "linux-$upstream/drivers/block/xen-blkback"

sed -n 's/^Patch\([0-9][0-9]*\):[[:space:]]*\([^[:space:]]*\).*/\1 \2/p' "$W/qlk/kernel.spec.in" |
	sort -n | awk '{ print $2 }' > "$W/qubes-spec-patches.txt"
[ -s "$W/qubes-spec-patches.txt" ] || { echo "no PatchN: lines in kernel.spec.in at $tag" >&2; exit 1; }
grep -l -E '^(\+\+\+|---) [ab]/drivers/block/xen-blkback/' "$W"/qlk/*.patch 2>/dev/null |
	xargs -r -n1 basename > "$W/qubes-patch-files-touching-blkback.txt" || true
: > "$W/qubes-patches-touching-blkback.txt"
while read -r p; do
	[ -f "$W/qlk/$p" ] || { echo "spec patch $p missing at $tag" >&2; exit 1; }
	if grep -q '^+++ b/drivers/block/xen-blkback/' "$W/qlk/$p"; then
		echo "$p" >> "$W/qubes-patches-touching-blkback.txt"
		patch -p1 -F0 -s -d "$W/tree" < "$W/qlk/$p"
	fi
done < "$W/qubes-spec-patches.txt"
log "qubes spec patches: $(wc -l < "$W/qubes-spec-patches.txt"), touching xen-blkback: $(wc -l < "$W/qubes-patches-touching-blkback.txt") (patch files in the tag touching it: $(wc -l < "$W/qubes-patch-files-touching-blkback.txt"))"

cp -a "$W/tree/drivers/block/xen-blkback" "$W/src-stock"
cp -a "$W/tree" "$W/tree-p1"
patch -p1 -F0 --no-backup-if-mismatch -d "$W/tree-p1" < "$(ls "$KIT"/patches/0001-*.patch)" | tee "$W/apply-p1.log"
cp -a "$W/tree-p1/drivers/block/xen-blkback" "$W/src-p1"
cp -a "$W/tree" "$W/tree-patched"
for p in "$KIT"/patches/000*.patch; do
	patch -p1 -F0 --no-backup-if-mismatch -d "$W/tree-patched" < "$p" | tee -a "$W/apply-series.log"
done
cp -a "$W/tree-patched/drivers/block/xen-blkback" "$W/src-patched"
rm -rf "$W/tree" "$W/tree-p1" "$W/tree-patched"
printf 'flavor=%s\nvr=%s\nkver=%s\nupstream=%s\ntag=%s\n' "$flavor" "$vr" "$kver" "$upstream" "$tag" > "$W/build.env"
log "sources ready in $W (apply log: apply-series.log)"
