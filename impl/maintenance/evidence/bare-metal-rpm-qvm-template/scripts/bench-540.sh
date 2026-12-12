#!/bin/bash
# core-admin-client#540: interleaved A/B of the real extract_rpm() and import_root_img() from the python3-qubesadmin
# trees of the two RPMs (main 9bd168a0 = px2base540, PR head acd747bd = px2pr540), one fresh python3 per run,
# in dom0 of the bare-metal Qubes OS 4.3.2 host, on the debian-13-xfce template RPM. The fake root volume
# sha256-hashes the stream instead of writing it to a pool (as in the PR body). No package is installed for this.
set -u
P=/root/e2e/PX2; W=/var/tmp/e2e-px2/b540; RPM=/var/tmp/e2e-px2/d13x.rpm; NAME=debian-13-xfce; REPS=${1:-5}
OUT=$P/logs/bench-540.jsonl; ENV=$P/logs/bench-540-env.txt
T=$P/trees; SP=usr/lib/python3.13/site-packages
while ! grep -q DONE $P/logs/bench-1007-env.txt 2>/dev/null; do sleep 20; done
mkdir -p $W; : > $OUT
{
echo "# start $(date -u +%FT%TZ)"
echo "# host: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2-); dom0 vcpus=$(nproc); dom0 kernel $(uname -r); xen $(xl info | awk '/xen_version/{print $3}'); $(python3 --version); $(cat /etc/qubes-release)"
echo "# KSM in dom0: run=$(cat /sys/kernel/mm/ksm/run) pages_shared=$(cat /sys/kernel/mm/ksm/pages_shared) full_scans=$(cat /sys/kernel/mm/ksm/full_scans)"
echo "# $(rpm -q rpm tar zlib-ng-compat libzstd python3 | tr '\n' ' ')"
echo "# rpm: $(ls -l $RPM | awk '{print $5}') bytes, $(sha256sum $RPM | cut -c1-64)"; rpm -K $RPM | sed 's/^/# /'
sha256sum $T/px2base540/$SP/qubesadmin/tools/qvm_template*.py $T/px2pr540/$SP/qubesadmin/tools/qvm_template*.py | sed 's/^/# /'
echo "# running domains: $(xl list | tail -n +2 | wc -l); uptime: $(uptime)"
} > $ENV
rm -rf $W/src; mkdir -p $W/src
python3 $P/bin/worker.py stock $T/px2base540/$SP extract $RPM $NAME $W/src 0 > $W/setup.json || { echo SETUP_FAILED >> $ENV; exit 1; }
cat $W/setup.json >> $ENV
SRC=$W/src/var/lib/qubes/vm-templates/$NAME
for rep in $(seq 1 $REPS); do
  if [ $((rep % 2)) = 1 ]; then order="stock patched"; else order="patched stock"; fi
  for mode in extract import; do
    for arm in $order; do
      [ $arm = stock ] && tree=$T/px2base540/$SP || tree=$T/px2pr540/$SP
      if [ $mode = extract ]; then d=$W/x-$arm-$rep; rm -rf $d; mkdir -p $d; else d=$SRC; fi
      python3 $P/bin/worker.py $arm $tree $mode $RPM $NAME $d $rep >> $OUT || echo "{\"arm\": \"$arm\", \"mode\": \"$mode\", \"rep\": $rep, \"ok\": false}" >> $OUT
      if [ $mode = extract ]; then rm -rf $d; fi
    done
  done
done
rm -rf $W
echo "# KSM in dom0 at end: run=$(cat /sys/kernel/mm/ksm/run) pages_shared=$(cat /sys/kernel/mm/ksm/pages_shared)" >> $ENV
echo "# end $(date -u +%FT%TZ); running domains: $(xl list | tail -n +2 | wc -l); uptime: $(uptime)" >> $ENV
echo DONE >> $ENV
