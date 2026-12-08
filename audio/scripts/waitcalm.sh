#!/bin/bash
# Runs in dom0. Waits (max $1 seconds, default 600) until the shared nested lab is calm:
# sum of xentop CPU% over all domains except sys-whonix below 150%. Prints the last sample.
max=${1:-600}
start=$(date +%s)
while :; do
  s=$(xentop -b -i 2 -d 3 2>/dev/null | awk '/NAME/{n++} n==2 && $1!="NAME" && $1!~/sys-whonix/ {t+=$4} END{print int(t)}')
  now=$(date +%s)
  if [ "${s:-999}" -lt 150 ]; then echo "calm: sum_cpu=${s}% at $(date -u +%T)"; exit 0; fi
  if [ $((now - start)) -ge "$max" ]; then echo "NOT calm after ${max}s: sum_cpu=${s}%"; exit 1; fi
  sleep 10
done
