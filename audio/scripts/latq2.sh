#!/bin/bash
# Runs inside pb-audio-1 as user: play zeros with PulseAudio tlength request $1 bytes for ~40 s,
# profile the qube's PipeWire for 10 s starting 6 s after start, print node.latency.
L=$1
pacat --latency="$L" --rate=44100 --format=s16le --channels=2 < /dev/zero > /dev/null 2>&1 &
p=$!
sleep 6
echo "=== qube: tlength request $L bytes; min-quantum drop-in: $(cat ~/.config/pipewire/pipewire.conf.d/99-pb-minq.conf 2>/dev/null | grep -o 'min-quantum = [0-9]*' || echo none)"
pactl list sink-inputs | grep -E 'node.latency'
python3 /tmp/threadprof.py 10 '^pipewire' | grep -E 'host=|data-loop|evtchn|^ +[0-9.]+ +[0-9.]+ +[0-9]+ +/usr'
sleep 22
kill "$p"; wait "$p" 2>/dev/null
