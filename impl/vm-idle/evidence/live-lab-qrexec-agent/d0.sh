#!/bin/bash
# d0.sh <name> <timeout_s> ; dom0 command on stdin. Runs it through the lab's locked hvc1 transport
# (/srv/qubes-lab/scripts/dom0-exec-locked.sh, unmodified) under ulimit -v 8000000, and keeps a raw log
# raw/<HHMMSS>-<name>.txt with host UTC times, host pgrep before/after, the command, its output and rc.
set -u
L=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/qrexec/lab
R=$L/raw
mkdir -p "$R"
name=$1; to=$2; cmd=$(cat)
f="$R/$(date -u +%H%M%S)-$name.txt"
{
  echo "### host_utc_start=$(date -u +%FT%T.%3NZ) timeout=$to transport=dom0-exec-locked.sh(hvc1)"
  echo "### host_pgrep_before (dom0-exec|qemu-system-x86_64 -name qubes):"
  pgrep -af "dom0-exec|qemu-system-x86_64 -name qubes" | cut -c1-200
  echo "### cmd:"; printf '%s\n' "$cmd"; echo "### output:"
} > "$f"
( ulimit -v 8000000; exec /srv/qubes-lab/scripts/dom0-exec-locked.sh "$cmd" "$to" ) >> "$f" 2>&1; rc=$?
{
  echo "### rc=$rc host_utc_end=$(date -u +%FT%T.%3NZ)"
  echo "### host_pgrep_after:"
  pgrep -af "dom0-exec|qemu-system-x86_64 -name qubes" | cut -c1-200
} >> "$f"
tr -d '\r' < "$f"
exit $rc
