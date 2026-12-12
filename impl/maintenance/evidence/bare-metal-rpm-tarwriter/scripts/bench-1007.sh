#!/bin/bash
# core-admin#1007: interleaved A/B of tarwriter.get_sparse_map() CPU time, using the tarwriter.py files
# taken from the two RPMs (main e27c86b6 = px2base1007, PR head 5ba01b24 = px2pr1007), one fresh python3
# process per run, in dom0 of the bare-metal Qubes OS 4.3.2 host. No package is installed for this part.
set -u
P=/root/e2e/PX2; W=/var/tmp/e2e-px2; OUT=$P/logs/bench-1007.jsonl; ENV=$P/logs/bench-1007-env.txt
A=$P/trees/px2base1007/usr/lib/python3.13/site-packages/qubes/tarwriter.py
B=$P/trees/px2pr1007/usr/lib/python3.13/site-packages/qubes/tarwriter.py
S=$P/bin/bench_scan.py
mkdir -p $P/logs; : > $OUT
{
echo "# start $(date -u +%FT%TZ)"
echo "# host: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2-); dom0 vcpus=$(nproc); dom0 kernel $(uname -r); xen $(xl info | awk '/xen_version/{print $3}'); $(python3 --version); $(cat /etc/qubes-release)"
echo "# KSM in dom0: run=$(cat /sys/kernel/mm/ksm/run) pages_shared=$(cat /sys/kernel/mm/ksm/pages_shared) full_scans=$(cat /sys/kernel/mm/ksm/full_scans)"
echo "# stock (main e27c86b6)   $(sha256sum $A)"
echo "# patched (PR 5ba01b24)   $(sha256sum $B)"
echo "# running domains: $(xl list | tail -n +2 | wc -l); uptime: $(uptime)"
} > $ENV
# synthetic files: 2 GiB random data, worst case (every 400 KiB buffer zero but its last block)
[ -f $W/rand2g.img ] || head -c 2G /dev/urandom > $W/rand2g.img
[ -f $W/worst1g.img ] || python3 -c '
import sys
BUF = 409600; n = (1 << 30) // BUF
with open(sys.argv[1], "wb") as f:
    for k in range(n):
        f.seek(k * BUF + BUF - 512); f.write(b"\x01" * 512)
    f.truncate(n * BUF)' $W/worst1g.img
run(){ # img rounds
  local img=$1 n=$2
  echo "# image $img size=$(blockdev --getsize64 $img 2>/dev/null || stat -c %s $img)" >> $ENV
  for v in stock patched; do f=$A; [ $v = patched ] && f=$B; python3 $S $v $f $img count 0 >> $OUT; done
  for v in stock patched; do f=$A; [ $v = patched ] && f=$B; python3 $S $v $f $img time warmup >> $OUT; done
  for r in $(seq 1 $n); do
    if [ $((r % 2)) = 1 ]; then order="stock patched"; else order="patched stock"; fi
    for v in $order; do f=$A; [ $v = patched ] && f=$B
      python3 $S $v $f $img time $r | python3 -c 'import json,os,sys; d=json.loads(sys.stdin.read()); d["loadavg_1m"]=os.getloadavg()[0]; print(json.dumps(d))' >> $OUT
    done
  done
}
run /dev/qubes_dom0/vm-fedora-44-xfce-root 7
run /dev/qubes_dom0/vm-e2e-px2-empty-private 7
run $W/rand2g.img 7
run $W/worst1g.img 21
echo "# KSM in dom0 at end: run=$(cat /sys/kernel/mm/ksm/run) pages_shared=$(cat /sys/kernel/mm/ksm/pages_shared)" >> $ENV
echo "# end $(date -u +%FT%TZ); running domains: $(xl list | tail -n +2 | wc -l); uptime: $(uptime)" >> $ENV
echo DONE >> $ENV
