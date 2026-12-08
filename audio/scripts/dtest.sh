#!/bin/bash
# Runs in dom0. Usage: dtest.sh LABEL MODE SECS [pacork args]
# Schedules qtest.sh in pb-audio-1 to start at T (now+40 s), profiles dom0 from T+10 for SECS,
# then collects both reports. Timing is driven by the clocks, so slow qrexec does not matter.
label=$1; mode=$2; secs=$3; shift 3
qr() { qrexec-client -d pb-audio-1 -w 120 "user:$1" < /dev/null; }
load() { xentop -b -i 2 -d 2 2>/dev/null | awk '/NAME/{n++} n==2 && $1!="NAME" && $1!~/sys-whonix/ {t+=$4} END{print int(t)}'; }
T=$(( $(date +%s) + 40 ))
qr "nohup bash /tmp/qtest.sh $label $T $mode $secs $* > /dev/null 2>&1 < /dev/null & true"
now=$(date +%s); [ $((T + 10)) -gt "$now" ] && sleep $((T + 10 - now)) || echo "WARNING: dom0 started late by $((now - T - 10)) s"
lb=$(load)
t0=$(date +%s)
python3 /tmp/pb-audio-threadprof.py "$secs" 'pacat-simple-vchan .*202|^pipewire|wireplumber' > /tmp/pb-audio-d-$label.txt 2>&1
t1=$(date +%s)
la=$(load)
sleep 25
{
  echo "##### $label mode=$mode secs=$secs T=$T lab_load_before=${lb}% lab_load_after=${la}% (xentop sum excl. sys-whonix, 1000%=saturated)"
  qr "cat /tmp/qtest-$label.txt"
  echo "### dom0 $label"
  cat /tmp/pb-audio-d-$label.txt
  echo "dom0 pacat log lines in dom0 profile window:"
  awk -v t0="$t0" -v t1="$t1" '$1+0>=t0 && $1+0<=t1' /home/user/.xsession-errors | sed -E 's/^ *[0-9]+\.[0-9]+ //' | sort | uniq -c | sort -rn | head -6
} | tee /tmp/pb-audio-$label.txt
