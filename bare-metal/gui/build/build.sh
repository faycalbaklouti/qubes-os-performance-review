#!/bin/bash
# One-command rebuild of dummyqbs_drv.so, stock and patched, for one qubes-gui-agent version,
# in a capped Fedora 44 container.
#
#   build/build.sh                     newest qubes-gui-agent in the R4.3 vm/fc44 repos
#   build/build.sh 4.3.21-1.fc44       a given version-release
#   build/build.sh 4.3.22-1.fc44 /path/to/other.patch
#
# Output: build/out/VERSION-RELEASE/ (drivers, SHA256SUMS, logs) and kit/drivers/VERSION-RELEASE/
# (the two drivers the run scripts push to the qube). Needs podman, python3 and zstd.
set -euo pipefail
GUI=$(cd "$(dirname "$0")/.." && pwd)
VER=${1:-$(python3 "$GUI/build/repoquery.py" newest qubes-gui-agent)}
PATCH=${2:-$GUI/patch/gui-0001-dummyqbs-grant-share-only-window-backing-pixmaps.patch}
IMAGE=${IMAGE:-registry.fedoraproject.org/fedora:44}
CNAME=perf2bm-gui-build
OUT=$GUI/build/out/$VER
CACHE=$GUI/build/cache

mkdir -p "$OUT" "$CACHE/rpms" "$CACHE/dnf"
python3 "$GUI/build/repoquery.py" list qubes-gui-agent > "$OUT/repo-versions.txt"
python3 "$GUI/build/repoquery.py" fetch qubes-gui-agent "$VER" "$CACHE/rpms" > "$OUT/provenance.txt"
cp "$PATCH" "$OUT/"

trap 'podman rm -f "$CNAME" > /dev/null 2>&1 || true' EXIT
podman run --rm --name "$CNAME" --memory 3g --memory-swap 3g --cpus 4 \
    -v "$GUI:/kit:ro" -v "$CACHE/rpms:/srpms:ro" -v "$OUT:/out" -v "$CACHE/dnf:/var/cache/libdnf5" \
    "$IMAGE" bash /kit/build/in-container.sh "$VER" "/out/$(basename "$PATCH")" 2>&1 | tee "$OUT/build.log"

mkdir -p "$GUI/kit/drivers/$VER"
cp "$OUT/dummyqbs_drv.stock.so" "$OUT/dummyqbs_drv.patched.so" "$GUI/kit/drivers/$VER/"
(cd "$GUI/kit/drivers/$VER" && sha256sum dummyqbs_drv.stock.so dummyqbs_drv.patched.so > SHA256SUMS)
[ -s "$GUI/kit/drivers/DEFAULT" ] || printf '%s\n' "$VER" > "$GUI/kit/drivers/DEFAULT"
echo "drivers for $VER: $GUI/kit/drivers/$VER"
cat "$GUI/kit/drivers/$VER/SHA256SUMS"
