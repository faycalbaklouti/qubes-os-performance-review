#!/bin/bash
# Runs inside pb-audio-1 as user. Usage: qtest.sh LABEL START_EPOCH MODE SECS [pacork args]
# Waits until START_EPOCH, starts the stream client, waits 10 s, profiles SECS seconds,
# stops the client, then reports journal lines logged by pipewire during the profile window.
label=$1; start=$2; mode=$3; secs=$4; shift 4
out=/tmp/qtest-$label.txt
now=$(date +%s); [ "$start" -gt "$now" ] && sleep $((start - now))
{
  echo "### qube $label mode=$mode start=$(date -u +%FT%TZ)"
  if [ "$mode" != none ]; then
    timeout $((secs + 30)) python3 /tmp/pacork.py "$mode" $((secs + 20)) "$@" > /tmp/pacork-$label.log 2>&1 < /dev/null &
    cpid=$!
  fi
  sleep 10
  pactl list short sinks 2>&1 | head -2
  pactl list short sources 2>&1 | grep -v monitor
  t0=$(date +%s)
  python3 /tmp/threadprof.py "$secs" 'pipewire|wireplumber|pacork|journald'
  t1=$(date +%s)
  pactl list sinks 2>&1 | grep -E 'Latency'
  pactl list sink-inputs 2>&1 | grep -E 'Sample|Latency'
  pactl list source-outputs 2>&1 | grep -E 'Sample|Latency'
  [ -n "$cpid" ] && kill "$cpid" 2>/dev/null
  echo "pipewire journal lines in profile window: $(journalctl --user -u pipewire --since @$t0 --until @$t1 --no-pager -q | wc -l)"
  journalctl --user -u pipewire --since @$t0 --until @$t1 --no-pager -q | sed -E 's/^.*mod.qubes-audio: //; s/[0-9]+/N/g' | sort | uniq -c | sort -rn | head -4
  echo "### qube $label end=$(date -u +%FT%TZ)"
} > "$out" 2>&1
