#!/bin/bash
# usage: [WORKLOADS="term browser"] [PAIRS=N] [WINCHECK=0] [LOGDIR=name] dryrun/xorg-container/run.sh [VERSION-RELEASE]
# Xen-free dry run of the qube-side scripts and the drivers in a capped Fedora 44 container (see
# in-container.sh). Logs: dryrun/logs/${LOGDIR:-xorg-container}/.
set -euo pipefail
GUI=$(cd "$(dirname "$0")/../.." && pwd)
VER=${1:-$(cat "$GUI/kit/drivers/DEFAULT")}
OUT=$GUI/dryrun/logs/${LOGDIR:-xorg-container}
CNAME=perf2bm-gui-xorg
rm -rf "$OUT"
mkdir -p "$OUT"
trap 'podman rm -f "$CNAME" > /dev/null 2>&1 || true' EXIT
podman run --rm --name "$CNAME" --memory 3g --memory-swap 3g --cpus 4 --shm-size 512m \
    -e WORKLOADS="${WORKLOADS:-idle term gtkimg browser}" -e PAIRS="${PAIRS:-1}" -e WINCHECK="${WINCHECK:-1}" \
    -v "$GUI:/kit:ro" -v "$GUI/build/cache/rpms:/srpms:ro" -v "$OUT:/out" -v "$GUI/build/cache/dnf:/var/cache/libdnf5" \
    registry.fedoraproject.org/fedora:44 bash /kit/dryrun/xorg-container/in-container.sh "$VER" 2>&1 | tee "$OUT/run.log"
