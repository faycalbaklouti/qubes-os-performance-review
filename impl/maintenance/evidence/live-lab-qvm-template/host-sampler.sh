#!/bin/bash
# Samples the host every 0.5 s; writes a line only when the set of lab-related processes changes.
# Line: UTC time, qemu lab VM pids, then every dom0-exec/flock process (pid + args cut to 400 chars) joined by '|'.
# Calls of this lab node carry the marker "perf2b2-ac" in their args; any other dom0-exec line is another session's call.
ulimit -v 8000000
L=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/adminclient/lab
out=$L/host/host-sampler.txt
echo "$(date -u +%FT%T.%3NZ) SAMPLER-START pid=$$" >> "$out"
prev=""
while [ ! -e "$L/host/sampler.stop" ]; do
  q=$(pgrep -f "qemu-system-x86_64 -name qubes" | tr '\n' ' ')
  d=$(pgrep -af "dom0-exec" | grep -v -e host-sampler -e "pgrep -af" | cut -c1-400 | tr '\n' '|')
  cur="qemu=[$q] dom0exec=[$d]"
  if [ "$cur" != "$prev" ]; then printf '%s %s\n' "$(date -u +%FT%T.%3NZ)" "$cur" >> "$out"; prev=$cur; fi
  sleep 0.5
done
echo "$(date -u +%FT%T.%3NZ) SAMPLER-STOP" >> "$out"
