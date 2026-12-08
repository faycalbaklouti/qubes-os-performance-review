#!/bin/bash
# Runs inside pb-audio-1 as user. Replays the PulseAudio buffer request of dom0's
# "pacat-simple-vchan -l" (tlength 4096 B, ADJUST_LATENCY, s16le 44.1 kHz stereo) and of
# larger tlength values against this qube's PipeWire (which, like a real-hardware dom0, has no
# DMI "VM" match, so the PipeWire "running in a VM" min-quantum override does not apply), and
# measures the resulting node.latency and graph cycle rate (pipewire data-loop syscalls/s).
for L in "$@"; do
  pacat --latency="$L" --rate=44100 --format=s16le --channels=2 < /dev/zero > /dev/null 2>&1 &
  p=$!
  sleep 6
  echo "=== tlength request $L bytes"
  pactl list sink-inputs | grep -E 'node.latency|pulse.attr|Buffer Latency|Sink Latency'
  python3 /tmp/threadprof.py 10 '^pipewire ' | grep -E 'data-loop|host='
  kill "$p"; wait "$p" 2>/dev/null
  sleep 8
done
