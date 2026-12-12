#!/bin/bash
# window.sh <name> <timeout_s> <dom0-cmd-file>: one measurement window = one locked dom0 call (d0.sh),
# with host pgrep before/after and a 1 s host sampler; dom0-exec processes without the tag
# "perf2b2-appmenus-lab2" in their command line are counted as foreign. Writes win-<name>/status last.
set -u
ulimit -v 8000000
LAB=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/appmenus/lab2
name=$1; to=$2; cmdfile=$3
W=$LAB/win-$name; mkdir -p "$W"; stop=$W/sampler.stop; rm -f "$stop" "$W/status"
{ date -u +%FT%T.%3NZ; pgrep -af "dom0-exec|qemu-system-x86_64 -name qubes" | cut -c1-400; } > "$W/host-pgrep-before.txt"
bash $LAB/sampler.sh "$W/host-sampler.txt" "$stop" &
spid=$!
$LAB/d0.sh "$name" "$to" < "$cmdfile" > "$W/d0-stdout.txt" 2>&1; rc=$?
{ date -u +%FT%T.%3NZ; pgrep -af "dom0-exec|qemu-system-x86_64 -name qubes" | cut -c1-400; } > "$W/host-pgrep-after.txt"
touch "$stop"; wait $spid
grep -E "dom0-exec|dom0-ssh|hvc1\.sock" "$W/host-sampler.txt" | grep -v "qemu-system-x86_64 -name qubes" | grep -v "perf2b2-appmenus-lab2" > "$W/foreign-lines.txt"
nf=$(wc -l < "$W/foreign-lines.txt")
fp=$(awk '{print $2}' "$W/foreign-lines.txt" | sort -un | tr '\n' ' ')
qp=$(grep "qemu-system-x86_64 -name qubes" "$W/host-sampler.txt" | awk '{print $2}' | sort -un | tr '\n' ' ')
echo "WINDOW_DONE name=$name rc=$rc foreign_lines=$nf foreign_pids=[$fp] qemu_pids=[$qp] end=$(date -u +%FT%T.%3NZ)" > "$W/status"
