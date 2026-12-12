#!/bin/bash
# wait-step.sh <step> <max_s>: polls dom0 every 20 s with short locked calls (marker perf2b2-ac) until
# /tmp/perf2b2-ac/<step>.done exists; prints STEP_DONE <step> STEPRC=<n> or STEP_TIMEOUT <step>.
ulimit -v 8000000
L=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/adminclient/lab
step=$1; max=$2; start=$(date +%s); log=$L/host/poll-$step.log
while :; do
  out=$(/srv/qubes-lab/scripts/dom0-exec-locked.sh ": perf2b2-ac poll-$step
cat /tmp/perf2b2-ac/$step.done 2>/dev/null || echo NOT_DONE; tail -n 2 /tmp/perf2b2-ac/$step.log 2>/dev/null" 30 2>&1); rc=$?
  echo "$(date -u +%FT%T.%3NZ) rc=$rc $(printf '%s' "$out" | tr -d '\r' | tr '\n' ' ' | cut -c1-300)" >> "$log"
  r=$(printf '%s\n' "$out" | tr -d '\r' | grep -E -o '^STEPRC=[0-9]+' | head -1)
  if [ -n "$r" ]; then echo "STEP_DONE $step $r"; exit 0; fi
  if [ $(( $(date +%s) - start )) -ge "$max" ]; then echo "STEP_TIMEOUT $step"; exit 1; fi
  sleep 20
done
