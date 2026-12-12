#!/bin/bash
# window.sh <name> <timeout_s> : dom0 command on stdin; runs it through d0.sh while sampler.sh records
# host-side dom0-exec processes and dom0-ssh socket entries every 2 s; prints a sampler summary.
set -u
L=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/qrexec/lab
name=$1; to=$2; cmd=$(cat)
samp="$L/raw/$(date -u +%H%M%S)-$name-host-sampler.txt"
"$L/sampler.sh" "$samp" $((to + 60)) &
sp=$!
sleep 1
printf '%s\n' "$cmd" | "$L/d0.sh" "$name" "$to"; rc=$?
touch "$samp.stop"; wait $sp; rm -f "$samp.stop"
n=$(grep -c '^--- 20' "$samp")
nf=$(grep '^exec:' "$samp" | grep -vc 'perf2b2-agentidle')
ne=$(grep '^ssh_sock:' "$samp" | grep -vc 'LISTEN')
echo "### SAMPLER file=$samp samples=$n foreign_dom0_exec_lines=$nf dom0_ssh_nonlisten_lines=$ne"
grep '^exec:' "$samp" | grep -v 'perf2b2-agentidle' | sed 's/^exec: *[0-9]* *[0-9]* //' | sort | uniq -c | head -5
grep '^ssh_sock:' "$samp" | grep -v 'LISTEN' | sort | uniq -c | head -5
exit $rc
