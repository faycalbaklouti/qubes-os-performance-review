#!/bin/bash
# d0.sh <name> <timeout_s> ; dom0 command on stdin. Runs it through the lab's locked hvc1 transport
# (/srv/qubes-lab/scripts/dom0-exec-locked.sh) under ulimit -v, and keeps a raw log with command,
# output, rc and host UTC start/end in lab2/raw. Outer kill deadline 2*to+120 s, so a long wait for the
# shared lock can not cut a running dom0 command short.
set -u
ulimit -v 8000000
R=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/appmenus/lab2/raw
mkdir -p "$R"
name=$1; to=$2; cmd=$(cat)
f="$R/$(date -u +%H%M%S)-$name.txt"
{ echo "### host_utc_start=$(date -u +%FT%T.%3NZ) timeout=$to transport=dom0-exec-locked.sh(hvc1)"; echo "### cmd:"; printf '%s\n' "$cmd"; echo "### output:"; } > "$f"
nice -n 10 timeout $((2 * to + 120)) /srv/qubes-lab/scripts/dom0-exec-locked.sh "$cmd" "$to" >> "$f" 2>&1; rc=$?
echo "### rc=$rc host_utc_end=$(date -u +%FT%T.%3NZ)" >> "$f"
tr -d '\r' < "$f"
exit $rc
