#!/bin/bash
# One command for the whole build: fetch.sh (keys, RPM + SRPM, signed tag), then in-container.sh in a capped
# Fedora 41 container, then copies the three binaries into kit/bins/VERSION-RELEASE/ with SHA256SUMS and BUILD-INFO.txt.
#
# usage: build/build.sh [VERSION-RELEASE]      default 4.3.20-1.fc41
# Needs podman, python3, zstd, git, gpg and curl on the build host. Output: build/out/VERSION-RELEASE/, kit/bins/VERSION-RELEASE/.
set -euo pipefail
G=$(cd "$(dirname "$0")/.." && pwd)
VR=${1:-4.3.20-1.fc41}
IMAGE=${IMAGE:-registry.fedoraproject.org/fedora:41}
CNAME=perf2bm-guid-build
OUT=$G/build/out/$VR
PERF=<lab-run-0>/publish/qubes-os-performance-review/patches/qubes-gui-daemon
P=gui-0001-gui-common-ask-for-vchan-read-events-only-when-the-r.patch
declare -A WANT=([release4.3]=76ec16dd5cb13049ee521ac92ea7f163c6f1c7d39e8ec077f575a57272d1da90
    [main]=9441c84c97a9811dde79a6c1331b1f844bce4a883ef5029503a53a37d437d7b0)

for b in release4.3 main; do
    mkdir -p "$G/build/patches/$b"
    if [ ! -s "$G/build/patches/$b/$P" ]; then
        src=$PERF/$P
        [ "$b" = release4.3 ] && src=$PERF/release4.3/$P
        cp "$src" "$G/build/patches/$b/$P"
    fi
    echo "${WANT[$b]}  $G/build/patches/$b/$P" | sha256sum -c --quiet || { echo "patch $b has an unexpected sha256" >&2; exit 1; }
done
"$G/build/fetch.sh" "$VR"
rm -rf "$OUT"
mkdir -p "$OUT/logs" "$G/build/cache/dnf"
trap 'podman rm -f "$CNAME" > /dev/null 2>&1 || true' EXIT
podman rm -f "$CNAME" > /dev/null 2>&1 || true
podman image inspect "$IMAGE" --format '{{.Id}} {{.Digest}} created {{.Created}}' 2> /dev/null > "$OUT/logs/image.txt" || podman pull -q "$IMAGE" > "$OUT/logs/image.txt"
podman run --rm --name "$CNAME" --memory 3g --memory-swap 3g --pids-limit 4096 --cpus 4 \
    -v "$G:/kit:ro" -v "$G/build/cache/rpms:/rpms:ro" -v "$G/build/work/$VR:/src:ro" -v "$OUT:/out" \
    -v "$G/build/cache/dnf:/var/cache/libdnf5" \
    "$IMAGE" bash /kit/build/in-container.sh "$VR" 2>&1 | tee "$OUT/logs/build.log"

BIN=$G/kit/bins/$VR
rm -rf "$BIN"
mkdir -p "$BIN"
cp "$OUT/stock/qubes-guid" "$BIN/qubes-guid.stock"
cp "$OUT/patched/qubes-guid" "$BIN/qubes-guid.patched"
cp "$OUT/distro/qubes-guid" "$BIN/qubes-guid.distro"
(cd "$BIN" && sha256sum qubes-guid.stock qubes-guid.patched qubes-guid.distro > SHA256SUMS)
[ -s "$G/kit/bins/DEFAULT" ] || printf '%s\n' "$VR" > "$G/kit/bins/DEFAULT"
# shellcheck source=/dev/null
. "$G/build/work/$VR/source.env"
{
    echo "VERSION_RELEASE=$VR"
    echo "SOURCE_TAG=$SOURCE_TAG"
    echo "SOURCE_COMMIT=$SOURCE_COMMIT"
    echo "SOURCE_TAG_SIGNATURE=$SOURCE_TAG_SIGNATURE"
    echo "PATCH=build/patches/release4.3/$P sha256 ${WANT[release4.3]}"
    echo "COMPILER=$(cat "$OUT/compiler.txt")"
    echo "SIGNATURES=$(grep -c '^SIGNATURE OK' "$OUT/signatures.txt") of $(grep -c '^SIGNATURE ' "$OUT/signatures.txt") RPMs (binary, SRPM, debuginfo) OK with key $RELEASE_KEY_FPR"
    echo "SOURCE_CHECK=$(head -1 "$OUT/source-check.txt")"
    grep -E '^(BYTE-IDENTICAL|NOT byte|\.text|LOADDIFF|functions with the same size|masked|dynamic|DT_NEEDED)' "$OUT/compare.txt" | sed 's/^/STOCK_VS_SHIPPED=/'
    sed -n '/^== stock rebuild vs patched rebuild/,$p' "$OUT/compare.txt" | sed '1d; s/^ */STOCK_VS_PATCHED=/'
    sed 's/^/MARKER=/' "$OUT/markers.txt"
    sed 's/^/SMOKE=/' "$OUT/smoke.txt"
    echo "MODEL_TEST=$(grep -c '^MODEL' "$OUT/model-test.txt") runs, see build/out/$VR/model-test.txt"
    echo "BUILD_LOGS=build/out/$VR/logs/"
} > "$BIN/BUILD-INFO.txt"
cat "$BIN/BUILD-INFO.txt"
cat "$BIN/SHA256SUMS"
