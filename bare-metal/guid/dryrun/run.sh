#!/bin/bash
# usage: dryrun/run.sh      Dry run of everything in the kit that runs without Xen, on the AWS lab host, in one
# capped Fedora 41 container: static checks of every script, xq.py/evwin.py/clip.py under Xvfb, nslaunch.sh and
# detach.sh, counters.py and agent.sh against fake interrupt tables, abline.py + analyze.py on synthetic results.
# Output: dryrun/out/ (dryrun.log has one DRY PASS/FAIL/INFO line per check).
set -euo pipefail
G=$(cd "$(dirname "$0")/.." && pwd)
O=$G/dryrun/out
rm -rf "$O"
mkdir -p "$O" "$G/build/cache/dnf"
trap 'podman rm -f perf2bm-guid-dryrun > /dev/null 2>&1 || true' EXIT
podman rm -f perf2bm-guid-dryrun > /dev/null 2>&1 || true
podman run --rm --name perf2bm-guid-dryrun --memory 3g --memory-swap 3g --pids-limit 4096 --cpus 2 \
    --cap-add SYS_ADMIN --security-opt apparmor=unconfined \
    -v "$G:/g:ro" -v "$O:/out" -v "$G/build/cache/dnf:/var/cache/libdnf5" \
    registry.fedoraproject.org/fedora:41 bash /g/dryrun/in-container.sh 2>&1 | tee "$O/dryrun.log"
echo "DRY SUMMARY: $(grep -c '^DRY PASS' "$O/dryrun.log") pass, $(grep -c '^DRY FAIL' "$O/dryrun.log") fail, $(grep -c '^DRY INFO' "$O/dryrun.log") info" | tee -a "$O/dryrun.log"
