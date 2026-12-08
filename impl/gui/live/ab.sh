#!/bin/bash
# qube side (root): A/B of the dummyqbs driver on a second, private Xorg :1 (no GUI agent, no input
# devices), with a composite-redirect client and a fixed redraw load (xfce4-terminal, full redraw 4x/s).
# Same method as the reviewer's gui/evidence/ab3.sh; uses its redirect.py and abmeas.py.
D=/tmp/pbg
sed -e '/^Section "InputDevice"/,/^EndSection/d' -e '/InputDevice/d' -e '/glamoregl/d' \
    /etc/X11/xorg-qubes.conf > $D/xorg-ab.conf
printf 'Section "ServerFlags"\n        Option "AutoAddDevices" "false"\nEndSection\n' >> $D/xorg-ab.conf
LOOP='while :; do clear; ls -l /usr/bin | head -38; sleep 0.25; done'
for v in "$@"; do
    mkdir -p $D/mod_$v/drivers
    cp $D/dummyqbs_drv.$v.so $D/mod_$v/drivers/dummyqbs_drv.so
    /usr/libexec/Xorg :1 -config $D/xorg-ab.conf -modulepath $D/mod_$v,/usr/lib64/xorg/modules \
        -logfile $D/Xorg.1.$v.log -nolisten tcp -noreset -sharevts -novtswitch vt07 &
    XP=$!
    sleep 20
    echo "variant $v: driver sha256 $(sha256sum < $D/mod_$v/drivers/dummyqbs_drv.so | cut -c1-16)," \
        "Xorg.1 log: $(grep -c "dummyqbs_drv.so" $D/Xorg.1.$v.log) driver load line(s)," \
        "$(grep -c "(EE)" $D/Xorg.1.$v.log) (EE) line(s)"
    runuser -u user -- env DISPLAY=:1 python3 $D/redirect.py &
    RP=$!
    sleep 3
    runuser -u user -- env DISPLAY=:1 NO_AT_BRIDGE=1 xfce4-terminal --disable-server -T pbg-ab \
        --geometry 120x40 -x bash -c "$LOOP" > /dev/null 2>&1 &
    sleep 30
    TP=$(pgrep -n -x xfce4-terminal)
    python3 $D/abmeas.py $XP 40 $v $TP
    pkill -n -x xfce4-terminal; kill $RP; sleep 2; kill $XP; sleep 5; kill -9 $XP 2> /dev/null
done
