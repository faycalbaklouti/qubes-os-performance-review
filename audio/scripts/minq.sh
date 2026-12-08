#!/bin/bash
# Runs in dom0. For each case, plays zeros in pb-audio-1 with a low-latency PulseAudio request
# (pacat --latency=4096, i.e. ~5.8 ms, like games/WebRTC/WebAudio) and profiles the qube's
# PipeWire and dom0's pacat for this qube concurrently (read-only /proc sampling).
# Case "default": stock qube config.  Case "minq1024": qube-local drop-in
# default.clock.min-quantum = 1024 (the value Qubes already ships for dom0), pipewire restarted.
qr() { qrexec-client -d pb-audio-1 -w 120 "user:$1" < /dev/null; }
run() {
  label=$1
  T=$(( $(date +%s) + 25 ))
  qr "nohup bash -c 'sleep \$(( $T - \$(date +%s) )); timeout 40 pacat --latency=4096 --rate=44100 --format=s16le --channels=2 < /dev/zero > /dev/null 2>&1 & sleep 8; python3 /tmp/threadprof.py 15 \"^pipewire\" > /tmp/minq-$label.txt 2>&1; pactl list sink-inputs | grep -E \"node.latency\" >> /tmp/minq-$label.txt' > /dev/null 2>&1 < /dev/null & true"
  now=$(date +%s); sleep $(( T + 8 - now ))
  python3 /tmp/pb-audio-threadprof.py 15 'pacat-simple-vchan .*202' > /tmp/pb-audio-minq-d-$label.txt 2>&1
  sleep 30
  echo "##### $label"
  qr "cat /tmp/minq-$label.txt" | grep -E 'host=|data-loop|totals|^ +[0-9.]+ +[0-9.]+ +[0-9]+ +/|node.latency|evtchn'
  grep -E 'host=|pacat-simple-vc|evtchn' /tmp/pb-audio-minq-d-$label.txt | grep -v threadprof
}
run default
qr "mkdir -p ~/.config/pipewire/pipewire.conf.d && printf 'context.properties = {\n    default.clock.min-quantum = 1024\n}\n' > ~/.config/pipewire/pipewire.conf.d/99-pb-minq.conf && systemctl --user restart pipewire pipewire-pulse wireplumber && sleep 8 && echo restarted"
run minq1024
