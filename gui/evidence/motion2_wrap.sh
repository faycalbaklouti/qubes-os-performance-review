T0=$1; WID=$2
sleep $(( T0 + 18 - $(date +%s) ))
runuser -u user -- env DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority python3 /tmp/pbgui-motion.py $WID 100 20
