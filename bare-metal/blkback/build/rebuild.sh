#!/usr/bin/env bash
# One command to (re)build stock and patched xen-blkback.ko for a Qubes dom0 kernel.
# Usage: build/rebuild.sh <version-release> [kernel|kernel-latest]
#        build/rebuild.sh --newest      newest kernel + kernel-latest in current and current-testing
#   e.g. build/rebuild.sh 6.18.66-1     -> modules/6.18.66-1.qubes.fc41.x86_64/{stock,patched,distro}/
set -euo pipefail

KIT=$(cd "$(dirname "$0")/.." && pwd)
IMAGE=${IMAGE:-localhost/perf2bm-blkback-builder:f41}
META=$KIT/versions/repo-kernels-dom0-fc41.json
QMSK_FPR=427F11FD0FAA4B080123F01CDDFA1A3E36879494

die() { echo "rebuild: $*" >&2; exit 1; }

get_qubes_key() {
	local k=$KIT/build/keys/qubes-release-4.3-signing-key.asc gh rel_fpr
	[ -s "$k" ] && return 0
	mkdir -p "$KIT/build/keys"
	gh=$(mktemp -d)
	curl -fsSL -o "$gh/master.asc" https://keys.qubes-os.org/keys/qubes-master-signing-key.asc
	curl -fsSL -o "$gh/release.asc" https://keys.qubes-os.org/keys/qubes-release-4.3-signing-key.asc
	gpg --homedir "$gh" --batch --quiet --import "$gh/master.asc" "$gh/release.asc" 2>/dev/null
	gpg --homedir "$gh" --batch --with-colons --fingerprint | grep -q "^fpr:::::::::$QMSK_FPR:" ||
		die "Qubes master signing key fingerprint mismatch"
	rel_fpr=$(gpg --homedir "$gh" --batch --with-colons --show-keys "$gh/release.asc" | awk -F: '$1 == "fpr" { print $10; exit }')
	gpg --homedir "$gh" --batch --with-colons --check-signatures "$rel_fpr" 2>/dev/null |
		grep -q "^sig:!:[^:]*:[^:]*:${QMSK_FPR:24}:" || die "release key $rel_fpr is not signed by the Qubes master key"
	cp "$gh/release.asc" "$k"
	echo "$rel_fpr (certified by Qubes Master Signing Key $QMSK_FPR)" > "$k.fpr"
	rm -rf "$gh"
}

flavor_of() {
	python3 - "$META" "$1" <<'EOF'
import json, sys
meta, vr = sys.argv[1:]
names = {p["name"] for r in json.load(open(meta))["repos"].values()
         for p in r["packages"] if p["vr"] == vr and p["name"] in ("kernel", "kernel-latest")}
print(" ".join(sorted(names)))
EOF
}

build_one() {
	local flavor=$1 vr=$2 kver name
	case $vr in *.qubes.fc41) ;; *) vr=$vr.qubes.fc41 ;; esac
	kver=$vr.x86_64
	"$KIT/build/fetch-sources.sh" "$flavor" "$vr"
	name=perf2bm-blkback-build-${kver//[^a-zA-Z0-9_.-]/_}
	podman rm -f "$name" >/dev/null 2>&1 || true
	podman run --rm --name "$name" --cpus 4 --memory 4g --memory-swap 4g --pids-limit 4096 \
		--network none -v "$KIT:/kit" "$IMAGE" /kit/build/in-container-build.sh "$kver"
}

index() {
	{
		echo "# Built xen-blkback modules"
		echo
		echo "| uname -r | flavor | patched sha256 | p1 sha256 | stock sha256 | vermagic = distro (stock/p1/patched) | stock code vs distro | W=1 warnings (stock/p1/patched) |"
		echo "|---|---|---|---|---|---|---|---|"
		for info in "$KIT"/modules/*/BUILD-INFO.txt; do
			[ -e "$info" ] || continue
			local d=${info%/BUILD-INFO.txt} k
			k=${d##*/}
			awk -v k="$k" -v fl="$(sed -n 's/^flavor=//p' "$KIT/build/work/$k/build.env" 2>/dev/null)" '
				/^stock module/ { m = "stock" } /^p1 module/ { m = "p1" } /^patched module/ { m = "patched" }
				/sha256:/ && m != "" && !/text/ { sha[m] = substr($2, 1, 16) }
				/vermagic:/ && m != "" { vm[m] = ($0 ~ /matches distro/) ? "yes" : "NO" }
				/code vs distro:/ && m == "stock" { sub(/.*code vs distro: /, ""); sv = $0 }
				/build warnings:/ && m != "" { w[m] = $NF }
				END { printf "| %s | %s | %s... | %s... | %s... | %s/%s/%s | %s | %s/%s/%s |\n", k, fl, sha["patched"], sha["p1"], sha["stock"], vm["stock"], vm["p1"], vm["patched"], sv, w["stock"], w["p1"], w["patched"] }
			' "$info"
		done
	} > "$KIT/modules/INDEX.md"
	cat "$KIT/modules/INDEX.md"
}

[ $# -ge 1 ] || die "usage: $0 <version-release> [kernel|kernel-latest] | --newest"
podman image exists "$IMAGE" || "$KIT/build/mkimage.sh"
get_qubes_key
python3 "$KIT/versions/query-repo-kernels.py" --sub dom0/fc41 --json "$META" > "$KIT/versions/repo-kernels-dom0-fc41.txt"

if [ "$1" = --newest ]; then
	while read -r flavor vr; do build_one "$flavor" "$vr"; done < <(python3 "$KIT/versions/query-repo-kernels.py" --newest)
else
	vr=$1
	case $vr in *.qubes.fc41) ;; *) vr=$vr.qubes.fc41 ;; esac
	flavor=${2:-$(flavor_of "$vr")}
	case $flavor in kernel | kernel-latest) ;; '') die "$vr is not in the R4.3 dom0 repos" ;; *) die "$vr is both kernel and kernel-latest; pass the flavor" ;; esac
	build_one "$flavor" "$vr"
fi
index
