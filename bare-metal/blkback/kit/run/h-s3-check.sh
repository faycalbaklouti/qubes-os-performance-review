#!/usr/bin/env bash
# (h) Does this host support S3? Read-only report; never suspends, no module swap.
# Usage: kit/run/h-s3-check.sh <ssh-target>
set -euo pipefail
T=${1:?ssh target, e.g. root@host}
B=$(dirname "$0")/../bin/bbkit
"$B" "$T" push
"$B" "$T" run h --label s3
