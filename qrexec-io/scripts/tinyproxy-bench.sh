#!/bin/bash
# Lab only, root in the throwaway qube: relay 256 MiB through a private tinyproxy instance
# (Qubes updates-proxy config, other port) and count its syscalls. Everything in RAM.
set -u
D=/tmp/qrx-tp; mkdir -p $D/www; truncate -s 256M $D/www/big
grep -v -E "^(User|Group|PidFile|Port|Syslog|Filter)" /etc/tinyproxy/tinyproxy-updates.conf > $D/tp.conf 2>/dev/null || \
  grep -v -E "^(User|Group|PidFile|Port|Syslog|Filter)" /usr/share/qubes/tinyproxy-updates.conf > $D/tp.conf 2>/dev/null
ls /etc/tinyproxy/ 2>/dev/null | tr '\n' ' '; echo
printf 'Port 18082\nUser root\nGroup root\nPidFile "%s/tp.pid"\nLogFile "%s/tp.log"\n' $D $D >> $D/tp.conf
(cd $D/www && exec python3 -m http.server 18000 --bind 127.0.0.1 >/dev/null 2>&1) &
HTTPD=$!
tinyproxy -d -c $D/tp.conf >/dev/null 2>&1 &
TP=$!
sleep 3
# direct (no proxy) for reference
curl -s -o /dev/null -w "direct: %{size_download} bytes in %{time_total} s\n" http://127.0.0.1:18000/big
read -r u0 s0 <<<"$(awk '{print $14, $15}' /proc/$TP/stat)"
curl -s -x http://127.0.0.1:18082 -o /dev/null -w "via tinyproxy: %{size_download} bytes in %{time_total} s\n" http://127.0.0.1:18000/big
read -r u1 s1 <<<"$(awk '{print $14, $15}' /proc/$TP/stat)"
echo "tinyproxy CPU for 256 MiB: user $(( (u1-u0) ))0 ms sys $(( (s1-s0) ))0 ms (clock ticks x10)"
/opt/qrx/strace -f -c -o $D/tp.strace -p $TP 2>/dev/null &
ST=$!; sleep 2
curl -s -x http://127.0.0.1:18082 -o /dev/null -w "via tinyproxy (straced): %{size_download} bytes in %{time_total} s\n" http://127.0.0.1:18000/big
sleep 1; kill -INT $ST; sleep 2
awk '$4 ~ /^[0-9]+$/ && NF>=5 {print $4, $NF}' $D/tp.strace | sort -rn | head -6 | tr '\n' ' '; echo; grep total $D/tp.strace
kill $TP $HTTPD 2>/dev/null; rm -rf $D
