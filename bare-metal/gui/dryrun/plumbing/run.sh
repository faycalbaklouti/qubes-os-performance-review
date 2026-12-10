#!/bin/bash
# usage: dryrun/plumbing/run.sh   (see in-container.sh; logs in dryrun/logs/plumbing.log)
set -euo pipefail
GUI=$(cd "$(dirname "$0")/../.." && pwd)
CNAME=perf2bm-gui-plumb
trap 'podman rm -f "$CNAME" > /dev/null 2>&1 || true' EXIT
mkdir -p "$GUI/dryrun/logs"
podman run --rm --name "$CNAME" --memory 3g --memory-swap 3g --cpus 4 \
    -v "$GUI:/kit:ro" -v "$GUI/build/cache/rpms:/srpms:ro" \
    registry.fedoraproject.org/fedora:44 bash /kit/dryrun/plumbing/in-container.sh 2>&1 | tee "$GUI/dryrun/logs/plumbing.log"
