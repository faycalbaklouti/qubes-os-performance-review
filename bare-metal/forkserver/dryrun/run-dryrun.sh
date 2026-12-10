#!/bin/bash
# Usage (on the AWS host): forkserver/dryrun/run-dryrun.sh
# Runs every check that needs no Xen in one capped Fedora 44 container and
# keeps the logs in forkserver/dryrun/out-<UTC time>/.
set -euo pipefail
fork=$(cd "$(dirname "$0")/.." && pwd)
out=$fork/dryrun/out-$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$out"
name=perf2bm-fork-dryrun
podman rm -f "$name" > /dev/null 2>&1 || true
trap 'podman rm -f "$name" > /dev/null 2>&1 || true' EXIT
podman run --rm --name "$name" --memory 3g --cpus 4 \
    -v "$fork:/kit:ro" -v "$out:/out" \
    registry.fedoraproject.org/fedora:44 bash /kit/dryrun/inside.sh 2>&1 | tee "$out/dryrun.log"
echo "logs: $out"
