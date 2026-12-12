#!/bin/bash
# w2-start.sh <max_wait_s>: waits until the next foreign dom0-exec call seen by the host sampler has finished (or max_wait_s),
# then records the W2-before marks, launches W2 in dom0 and polls it to completion (wait-step.sh w2).
ulimit -v 8000000
L=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/adminclient/lab
max=$1; start=$(date +%s); n0=$(wc -l < "$L/host/host-sampler.txt"); seen=0
echo "WAIT_START $(date -u +%FT%T.%3NZ) sampler_line=$n0"
while :; do
  if [ $seen -eq 0 ] && tail -n +$((n0+1)) "$L/host/host-sampler.txt" | awk -F'dom0exec=' 'NF>1 && $2 !~ /^\[\]/ && $2 !~ /perf2b2-ac/ {f=1} END{exit !f}'; then seen=1; echo "FOREIGN_SEEN $(date -u +%FT%T.%3NZ)"; fi
  if [ $seen -eq 1 ] && tail -n 1 "$L/host/host-sampler.txt" | grep -q 'dom0exec=\[\]'; then echo "FOREIGN_DONE $(date -u +%FT%T.%3NZ)"; break; fi
  if [ $(( $(date +%s) - start )) -ge "$max" ]; then echo "QUIET_TIMEOUT $(date -u +%FT%T.%3NZ)"; break; fi
  sleep 1
done
"$L/win-mark.sh" W2-before > /dev/null
"$L/d0.sh" w2-launch 60 < "$L/w2-launch.cmd" > /dev/null; echo "W2_LAUNCHED rc=$? $(date -u +%FT%T.%3NZ)"
exec bash "$L/wait-step.sh" w2 3000
