#!/bin/bash
set -euo pipefail
NAME=perf2bm-fork-build
: "${SOURCE_TAG:?}" "${BUILT_FOR_VERSION:?}" "${COMPARE_REFS:?}"
trap 'echo "JOB-FAILED rc=$?"' ERR
echo "SOURCE_TAG=$SOURCE_TAG BUILT_FOR_VERSION=$BUILT_FOR_VERSION COMPARE_REFS=$COMPARE_REFS"
podman exec -e OUT=/out -e SOURCE_TAG="$SOURCE_TAG" -e BUILT_FOR_VERSION="$BUILT_FOR_VERSION" \
    -e PATCH=/out/applied.patch -e COMPARE_REFS="$COMPARE_REFS" "$NAME" bash /out/scripts/inner.sh build
echo JOB-DONE
