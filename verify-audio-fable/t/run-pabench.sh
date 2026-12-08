#!/bin/bash
# private pulseaudio (null sink) on the AWS host; removed afterwards
D=/srv/qubes-lab/runs/perf-broad-20261208/verify-audio-fable/t
export XDG_RUNTIME_DIR=$D/rt HOME=$D/home XDG_CONFIG_HOME=$D/home/.config
mkdir -p -m 700 "$XDG_RUNTIME_DIR" "$HOME"
pulseaudio -n --daemonize=no --exit-idle-time=-1 --disable-shm=1 --log-target=file:$D/pa.log \
  -L "module-null-sink sink_name=n" -L "module-native-protocol-unix" &
PA=$!
sleep 2
export PULSE_SERVER=unix:$XDG_RUNTIME_DIR/pulse/native
for hz in 0 47 172; do for l in glib native; do timeout 30 $D/pabench $l 8 $hz; done; done
echo "== strace -c (main thread only, hz=47, 5 s)"
for l in glib native; do timeout 30 strace -c -e trace=poll,ppoll,read,write,sendmsg,recvmsg,sendto,recvfrom -o $D/strace-$l.txt $D/pabench $l 5 47 >/dev/null; echo "-- $l"; awk "NR>2 && \$4+0>0 {print \$4, \$NF}" $D/strace-$l.txt | head -8; done
kill $PA; wait $PA 2>/dev/null
rm -rf "$XDG_RUNTIME_DIR" "$HOME"
