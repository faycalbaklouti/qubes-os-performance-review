#!/usr/bin/env bash
# Dry run of the kit without Xen: capped container, real driver and dom0 scripts,
# fake Qubes/Xen tools and /proc,/sys (dryrun/fakedom0). Output: dryrun/out/fake-dom0/.
set -euo pipefail
KIT=$(cd "$(dirname "$0")/.." && pwd)
OUTD=$KIT/dryrun/out/fake-dom0
rm -rf "$OUTD"
mkdir -p "$OUTD"
podman rm -f perf2bm-blkback-fakedom0 > /dev/null 2>&1 || true
podman run --rm --name perf2bm-blkback-fakedom0 --cpus 2 --memory 2g --memory-swap 2g \
	--pids-limit 2048 --network none -v "$KIT:/kit:ro" -v "$OUTD:/out" \
	localhost/perf2bm-blkback-builder:f41 bash /kit/dryrun/fakedom0/scenario.sh 2>&1 | tee "$OUTD/scenario.log"
