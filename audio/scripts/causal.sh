#!/bin/bash
# Runs in dom0. Checks whether an audio stream from pb-audio-1 changes lab-wide CPU load.
# Samples xentop every ~3 s: 30 s before, during a $1-second stream ($2 = mode), 60 s after.
dur=${1:-30}; mode=${2:-silence}
bash /tmp/pb-audio-waitcalm.sh 300 || echo "WARNING: lab not calm"
sample() {
  xentop -b -i 2 -d 2 2>/dev/null | awk -v tag="$1" '/NAME/{n++} n==2 && $1!="NAME" {t+=$4; if ($1 !~ /sys-whonix/) u+=$4; if ($1=="pb-audio-1") a=$4; if ($1=="Domain-0") d=$4} END{printf "%s %s sum_all=%d sum_excl_whonix=%d dom0=%.0f pb-audio-1=%.0f\n", strftime("%T"), tag, t, u, d, a}'
}
for i in $(seq 1 8); do sample pre; done
qvm-run -p --no-gui pb-audio-1 "nohup timeout $((dur + 5)) python3 /tmp/pacork.py $mode $dur > /tmp/pacork-causal.log 2>&1 < /dev/null & true"
echo "$(date +%T) stream started ($mode, ${dur}s)"
end=$(( $(date +%s) + dur ))
while [ "$(date +%s)" -lt "$end" ]; do sample during; done
echo "$(date +%T) stream should be finished"
for i in $(seq 1 15); do sample post; done
