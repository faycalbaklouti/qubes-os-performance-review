#!/bin/bash
# Usage: 00-preflight.sh [root@dom0-host]
# Copies the kit to dom0:$REMOTE_DIR, records versions and checks that the host
# is ready. Creates nothing but files under $REMOTE_DIR.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
p2f_load_config "${1:-}"
mkdir -p "$RESULTS_DIR"
out=$RESULTS_DIR/preflight-$(date -u +%Y%m%dT%H%M%SZ).txt
p2f_push
d0 "bash $P2F_RD/dom0/p2f-preflight-dom0.sh" | tee "$out"
echo "preflight log: $out"
