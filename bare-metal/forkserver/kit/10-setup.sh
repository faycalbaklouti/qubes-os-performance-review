#!/bin/bash
# Usage: 10-setup.sh [root@dom0-host]
# Clones $SRC_TEMPLATE twice (stock and patched), creates the test qubes,
# warms them up and enables preloading on the two disposable templates.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
p2f_load_config "${1:-}"
p2f_push
d0 "bash $P2F_RD/dom0/p2f-setup-dom0.sh"
mkdir -p "$RESULTS_DIR/setup"
d0 "tar -C $P2F_RD/setup -czf - ." | tar -C "$RESULTS_DIR/setup" -xzf -
echo "setup done; manifests in $RESULTS_DIR/setup/"
