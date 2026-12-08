#!/bin/bash
# Runs in dom0. Usage: runtest.sh LABEL MODE SECS [extra pacork args]
# MODE: corked|silence|record|none. Starts the client in pb-audio-1, profiles dom0 + qube for
# SECS (read-only /proc sampling), reports lab load before/after and the log lines produced.
label=$1; mode=$2; secs=${3:-45}; shift 3
qr() { qrexec-client -d pb-audio-1 -w 90 "user:$1" < /dev/null; }
load() { xentop -b -i 2 -d 2 2>/dev/null | awk '/NAME/{n++} n==2 && $1!="NAME" && $1!~/sys-whonix/ {t+=$4} END{print int(t)}'; }
echo "lab load before: $(load)% (xentop sum excl. sys-whonix; 1000% = saturated)"
t0=$(date +%s)
if [ "$mode" != none ]; then
  qr "nohup timeout $((secs + 60)) python3 /tmp/pacork.py $mode $((secs + 45)) $* > /tmp/pacork-$label.log 2>&1 < /dev/null & true"
fi
sleep 12
qr "pactl list short sinks; pactl list short sources | grep -v monitor; pactl list sinks | grep -E 'Latency'; pactl list sink-inputs | grep -E 'Sample|Latency'; pactl list source-outputs | grep -E 'Sample|Latency'" 2>&1 | sed 's/^/  qube: /'
bash /tmp/pb-audio-measure.sh "$label" "$secs" > /dev/null
echo "lab load after: $(load)%"
grep -v -E 'threadprof|grep -E|bash -c|qrexec-client' /tmp/pb-audio-$label.txt | grep -E '###|host=|wakeups|pb-audio|202 |pipewire|wireplumber|pacork|python3 /tmp/pacork|evtchn|journal'
t1=$(date +%s)
echo "dom0 pacat log lines in window ($t0..$t1):"
awk -v t0="$t0" -v t1="$t1" '$1+0>=t0 && $1+0<=t1' /home/user/.xsession-errors | sed -E 's/^ *[0-9]+\.[0-9]+ //' | sort | uniq -c | sort -rn | head -6
qr "echo qube pipewire journal lines in window: \$(journalctl --user -u pipewire --since @$t0 --until @$t1 --no-pager -q | wc -l); journalctl --user -u pipewire --since @$t0 --until @$t1 --no-pager -q | sed -E 's/^.*mod.qubes-audio: //; s/[0-9]+/N/g' | sort | uniq -c | sort -rn | head -4"
