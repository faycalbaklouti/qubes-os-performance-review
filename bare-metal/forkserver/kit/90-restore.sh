#!/bin/bash
# Usage: 90-restore.sh [--purge] [root@dom0-host]
# Removes every qube the kit created (only those with the perf2fork tag) and
# checks that $SRC_TEMPLATE is unchanged. --purge also deletes dom0:$REMOTE_DIR
# after copying its results here.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
purge=0
if [[ ${1:-} == --purge ]]; then
    purge=1
    shift
fi
p2f_load_config "${1:-}"
mkdir -p "$RESULTS_DIR"
d0 "bash $P2F_RD/dom0/p2f-restore-dom0.sh" | tee "$RESULTS_DIR/restore-$(date -u +%Y%m%dT%H%M%SZ).txt"
if ((purge)); then
    d0 "test -f $P2F_RD/.p2f-kit" || p2f_die "$REMOTE_DIR in dom0 has no .p2f-kit marker; not deleting it"
    d0 "cd $P2F_RD && tar -czf - --ignore-failed-read results setup src-template-* 2>/dev/null" |
        tar -C "$RESULTS_DIR" -xzf -
    d0 "rm -rf -- $P2F_RD"
    echo "removed $REMOTE_DIR from dom0 (results copied to $RESULTS_DIR)"
fi
