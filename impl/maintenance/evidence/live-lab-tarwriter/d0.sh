#!/bin/bash
# d0.sh <name> <timeout_s> ; dom0 command on stdin. Runs it through the lab's locked hvc1 transport
# (/srv/qubes-lab/scripts/dom0-exec-locked.sh, not modified) and keeps a raw log with command, output, rc and host UTC times.
# Every command is prefixed with the no-op ": perf2b2-coreadmin-lab;" so host process lists show which calls are mine.
set -u
ulimit -v 8000000
L=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/coreadmin/lab
R=$L/raw
name=$1; to=$2; cmd=": perf2b2-coreadmin-lab; $(cat)"
f="$R/$(date -u +%H%M%S-%3N)-$name.txt"
{ echo "### host_utc_start=$(date -u +%FT%T.%3NZ) timeout=$to transport=dom0-exec-locked.sh(hvc1)"; echo "### cmd:"; printf '%s\n' "$cmd"; echo "### output:"; } > "$f"
nice -n 10 /srv/qubes-lab/scripts/dom0-exec-locked.sh "$cmd" "$to" >> "$f" 2>&1; rc=$?
echo "### rc=$rc host_utc_end=$(date -u +%FT%T.%3NZ)" >> "$f"
echo "### raw_file=$f"
tr -d '\r' < "$f"
exit $rc
