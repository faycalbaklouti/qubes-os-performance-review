#!/bin/bash
# perf2bm (dom0): copy every throwaway qube's guest-sampler log into runs/guest-TAG/
# and measure each qube's wall-clock offset against dom0 (midpoint of the qvm-run call).
# Usage: collect-guest.sh TAG
set -u
Q=/root/perf2bm-s3br; G=$Q/runs/guest-$1
mkdir -p "$G"; : > "$G/offsets.txt"
for q in $(qvm-ls --running --raw-list | grep '^perf2bm-qm-' | sort); do
  b=$(date +%s.%N)
  gw=$(timeout 60 qvm-run -p "$q" 'date +%s.%N' < /dev/null)
  e=$(date +%s.%N)
  echo "$q $(python3 -c "print('%.3f' % ($gw - ($b + $e) / 2))") call_s=$(python3 -c "print('%.3f' % ($e - $b))")" >> "$G/offsets.txt"
  timeout 120 qvm-run -p "$q" 'cat /home/user/perf2bm/qsamp.log' < /dev/null > "$G/$q.log"
  echo "$q lines=$(wc -l < "$G/$q.log")"
done
cat "$G/offsets.txt"
