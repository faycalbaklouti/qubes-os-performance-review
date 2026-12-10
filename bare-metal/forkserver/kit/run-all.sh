#!/bin/bash
# Usage: run-all.sh [root@dom0-host]
# preflight -> setup -> measure -> collect. Restore stays a separate, explicit
# step (90-restore.sh) so the qubes can be inspected if something looks wrong.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
RUN_ID=${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}
export RUN_ID
"$here/00-preflight.sh" "$@"
"$here/10-setup.sh" "$@"
"$here/20-measure.sh" "$@"
"$here/30-collect.sh" "$@"
echo "done: read results/$RUN_ID/REPORT.md, then run: $here/90-restore.sh $*"
