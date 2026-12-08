#!/bin/bash
# Source-bound test (AWS host, no Xen): real pacat-simple-vchan.c, upstream (pre) vs
# proposed pa_mainloop patch (post), libvchan/QubesDB stubbed (stubs.c), real libpulse 16.1,
# private PulseAudio with a null sink.  Sequence: connect, one vchan event, the server drops
# the client connection (what a pipewire-pulse restart looks like to pacat:
# PA_ERR_CONNECTIONTERMINATED -> pulseaudio_reconnect()), one more vchan event.
# /proc/PID/syscall first field: 0 = blocked in read() (libvchan_wait), 7/271 = poll/ppoll (main loop).
D=$(cd "$(dirname "$0")" && pwd)
export XDG_RUNTIME_DIR=$D/rt HOME=$D/home XDG_CONFIG_HOME=$D/home/.config
mkdir -p -m 700 "$XDG_RUNTIME_DIR" "$HOME"
pulseaudio -n --daemonize=no --exit-idle-time=-1 --disable-shm=1 --log-target=file:$D/pa.log \
  -L "module-null-sink sink_name=n" -L "module-native-protocol-unix" -L "module-cli-protocol-unix" &
PA=$!
sleep 2
export PULSE_SERVER=unix:$XDG_RUNTIME_DIR/pulse/native
waitfor() { for i in $(seq 100); do [ "$(grep -c "$1" "$3")" -ge "$2" ] && return 0; sleep 0.1; done; return 1; }
for v in pre post; do
  echo "===== $v ($([ $v = pre ] && echo "upstream 4d8c251, GLib adapter" || echo "patched, pa_mainloop"))"
  L=$D/$v/log; : > $L
  $D/$v/pacat -l 0 testvm 2> $L & P=$!
  waitfor "Stream successfully created" 1 $L || { echo "no stream"; kill $P; continue; }
  sleep 0.5; kill -USR1 $P; sleep 1
  echo "event before reconnect: wait enter=$(grep -c "libvchan_wait.*enter" $L) return=$(grep -c "libvchan_wait.*return" $L) syscall=$(sudo -n cut -d" " -f1 /proc/$P/syscall)"
  C=$(pactl list short clients | grep -w pacat | cut -f1 | head -1)
  pacmd kill-client "$C" >/dev/null
  waitfor "Stream successfully created" 2 $L || echo "no second stream"
  echo "reconnect lines: $(grep -c "Reconnecting to PulseAudio" $L)"
  sleep 0.5; kill -USR1 $P; sleep 3
  echo "ONE event after reconnect: wait enter=$(grep -c "libvchan_wait.*enter" $L) return=$(grep -c "libvchan_wait.*return" $L) syscall=$(sudo -n cut -d" " -f1 /proc/$P/syscall) (3 s later)"
  sleep 6
  S=$(sudo -n cut -d" " -f1 /proc/$P/syscall)
  echo "9 s later: syscall=$S -> $([ "$S" = 0 ] && echo "HUNG in read() inside libvchan_wait: no timer, no QubesDB mic control, no PulseAudio I/O" || echo "back in the main loop (responsive)")"
  kill $P 2>/dev/null; wait $P 2>/dev/null; rm -f $D/$v/pacat.0.pid
done
kill $PA; wait $PA 2>/dev/null
rm -rf "$XDG_RUNTIME_DIR" "$HOME"
