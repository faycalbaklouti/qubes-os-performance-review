#!/bin/bash
# d0.sh <name> <timeout_s>; dom0 command on stdin. perf2b2 adminclient lab node.
# Runs the command through /srv/qubes-lab/scripts/dom0-exec-locked.sh (hvc1 console, flock on hvc1.lock),
# prefixed with a no-op marker line so the call is identifiable in host pgrep samples,
# and keeps a raw log with command, output, rc and host UTC times. Memory-capped (ulimit -v).
set -u
ulimit -v 8000000
R=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/adminclient/lab/raw
mkdir -p "$R"
name=$1; to=$2
cmd=": perf2b2-ac $name"$'\n'"$(cat)"
f="$R/$(date -u +%H%M%S-%3N)-$name.txt"
{ echo "### host_utc_start=$(date -u +%FT%T.%3NZ) timeout=$to transport=dom0-exec-locked.sh(hvc1)"; echo "### cmd:"; printf '%s\n' "$cmd"; echo "### output:"; } > "$f"
/srv/qubes-lab/scripts/dom0-exec-locked.sh "$cmd" "$to" >> "$f" 2>&1; rc=$?
echo "### rc=$rc host_utc_end=$(date -u +%FT%T.%3NZ)" >> "$f"
echo "### file=$f"
tr -d '\r' < "$f"
exit $rc
