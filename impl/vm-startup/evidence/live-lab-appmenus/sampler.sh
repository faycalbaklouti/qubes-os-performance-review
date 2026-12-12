#!/bin/bash
# sampler.sh <out> <stopfile>: once a second, host UTC time + each process whose command line matches
# dom0-exec or the lab VM's qemu (ps -eww, one line per process, args cut to 400 chars).
set -u
ulimit -v 8000000
out=$1; stop=$2
while [ ! -e "$stop" ]; do
  ts=$(date -u +%FT%T.%3NZ)
  ps -eww -o pid=,ppid=,args= | grep -E "[d]om0-exec|[q]emu-system-x86_64 -name qubes|[d]om0-ssh|[h]vc1\.sock" | cut -c1-400 | sed "s/^/$ts /" >> "$out"
  sleep 1
done
echo "$(date -u +%FT%T.%3NZ) SAMPLER_STOP" >> "$out"
