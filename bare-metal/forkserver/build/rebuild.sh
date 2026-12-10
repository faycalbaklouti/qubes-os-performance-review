#!/bin/bash
# Rebuild the fork-server overlay and RPMs from scratch, then check the overlay
# files against SHA256SUMS.
#
# Usage: rebuild.sh NEW_OUTPUT_DIR
#
# Runs scripts/inner.sh (setup, then build) in a fresh
# registry.fedoraproject.org/fedora:44 container named perf2bm-fork-rebuild,
# capped at 3 GiB of memory and 4 CPUs and removed on exit. Inputs come from
# this directory: version.env (tag, commit and official version to use),
# applied.patch and SHA256SUMS. The four overlay files must come out
# byte-identical to SHA256SUMS. The compiled binaries in the rebuilt RPMs are
# not expected to be bit-for-bit reproducible, so their hashes are not compared.
set -euo pipefail

KIT=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
OUTDIR=${1:?usage: rebuild.sh NEW_OUTPUT_DIR}
NAME=perf2bm-fork-rebuild
IMAGE=registry.fedoraproject.org/fedora:44
ENGINE=$(command -v podman || command -v docker)

if [ -e "$OUTDIR" ] && [ -n "$(ls -A "$OUTDIR")" ]; then
    echo "rebuild.sh: $OUTDIR is not empty; give a new output directory" >&2
    exit 2
fi
if "$ENGINE" container inspect "$NAME" >/dev/null 2>&1; then
    echo "rebuild.sh: a container named $NAME already exists; remove it first" >&2
    exit 2
fi
mkdir -p "$OUTDIR/logs"
OUTDIR=$(cd "$OUTDIR" && pwd)
# shellcheck source=version.env
. "$KIT/version.env"

remove_container() {
    if "$ENGINE" container inspect "$NAME" >/dev/null 2>&1; then
        "$ENGINE" rm -f "$NAME" >/dev/null
    fi
}
trap remove_container EXIT

"$ENGINE" run -d --name "$NAME" --memory 3g --cpus 4 \
    -v "$KIT:/kit:ro" -v "$OUTDIR:/out" "$IMAGE" sleep infinity >/dev/null
"$ENGINE" image inspect --format '{{.Id}} {{.Digest}} {{.Created}}' "$IMAGE" >"$OUTDIR/logs/image.txt"
"$ENGINE" exec -e OUT=/out "$NAME" bash /kit/scripts/inner.sh setup
"$ENGINE" exec -e OUT=/out -e SOURCE_TAG="$SOURCE_TAG" -e SOURCE_COMMIT="$SOURCE_COMMIT" \
    -e BUILT_FOR_VERSION="$BUILT_FOR_VERSION" -e PATCH=/kit/applied.patch \
    "$NAME" bash /kit/scripts/inner.sh build

cd "$OUTDIR"
diff <(cd "$KIT/rpms" && ls) <(cd rpms && ls)
grep -E '^[0-9a-f]{64}  overlay/' "$KIT/SHA256SUMS" >overlay.expected.sha256
if [ "$(wc -l <overlay.expected.sha256)" != 4 ]; then
    echo "rebuild.sh: expected 4 overlay entries in $KIT/SHA256SUMS" >&2
    exit 1
fi
sha256sum -c overlay.expected.sha256
echo "Same RPM file names as $KIT/rpms; their contents are not compared (compiled binaries are not bit-for-bit reproducible)."
echo "REBUILD-MATCH: the 4 overlay files match $KIT/SHA256SUMS"
