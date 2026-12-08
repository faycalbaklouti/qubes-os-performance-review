#!/bin/bash
# root, in the throwaway qube: A/B the dummyqbs driver on a second, private Xorg :1 (no agent, no input devices)
exec >> /tmp/ab3.log 2>&1
LOOP='while :; do clear; ls -l /usr/bin | head -45; sleep 0.25; done'
for v in patched stock patched stock; do
  if [ $v = installed ]; then MP=/usr/lib64/xorg/modules; else mkdir -p /tmp/mod_$v/drivers; cp /tmp/dummyqbs_drv.$v.so /tmp/mod_$v/drivers/dummyqbs_drv.so; MP=/tmp/mod_$v,/usr/lib64/xorg/modules; fi
  /usr/libexec/Xorg :1 -config /tmp/xorg-ab.conf -modulepath $MP -logfile /tmp/Xorg.1.$v.$$.$RANDOM.log -nolisten tcp -noreset -sharevts -novtswitch vt07 &
  XP=$!
  sleep 25
  grep -m1 -i "dummyqbs_drv.so" /tmp/Xorg.1.$v.log
  runuser -u user -- env DISPLAY=:1 python3 /tmp/redirect.py &
  RP=$!
  sleep 3
  runuser -u user -- env DISPLAY=:1 NO_AT_BRIDGE=1 xfce4-terminal --disable-server -T pbgui-ab --geometry 160x50 -x bash -c "$LOOP" &
  sleep 35
  TP=$(pgrep -n -x xfce4-terminal)
  python3 /tmp/abmeas.py $XP 40 $v $TP
  pkill -n -x xfce4-terminal; kill $RP; sleep 2; kill $XP; sleep 5; kill -9 $XP 2>/dev/null
done
echo ab3 done
