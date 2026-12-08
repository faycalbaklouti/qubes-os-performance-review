#!/bin/bash
# Runs in dom0. Usage: measure.sh LABEL SECONDS
# Profiles audio processes concurrently in dom0 and in pb-audio-1 (read-only /proc sampling).
label=$1
secs=${2:-60}
out=/tmp/pb-audio-$label.txt
{
  echo "### $label start $(date -u +%FT%TZ) secs=$secs"
  qrexec-client -d pb-audio-1 -w 90 "user:python3 /tmp/threadprof.py $secs 'pipewire|wireplumber|pacat|parec|pacork|journald'" < /dev/null > /tmp/pb-audio-q.$$ 2>&1 &
  python3 /tmp/pb-audio-threadprof.py "$secs" 'pacat-simple|pipewire|wireplumber|xenconsoled' > /tmp/pb-audio-d.$$ 2>&1
  wait
  echo "## qube pb-audio-1"
  cat /tmp/pb-audio-q.$$
  echo "## dom0"
  cat /tmp/pb-audio-d.$$
  echo "### $label end $(date -u +%FT%TZ)"
} > "$out"
rm -f /tmp/pb-audio-q.$$ /tmp/pb-audio-d.$$
cat "$out"
