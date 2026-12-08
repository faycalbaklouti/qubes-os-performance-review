#!/bin/sh
# One measured lifecycle step for throwaway qube pb-desk-1 (dom0, root). Arg: create|start|stop|remove
I=/sys/kernel/tracing/instances/pbdesk
VM=pb-desk-1
mark() { echo "PBMARK $1" > $I/trace_marker; }
case "$1" in
  create) mark create-begin; qvm-create $VM --label red --property memory=400 --property maxmem=1500 --property netvm= ; mark create-end ;;
  start)  mark start-begin; qvm-start $VM; mark start-end ;;
  stop)   mark stop-begin; qvm-shutdown --wait --timeout 120 $VM; mark stop-end ;;
  remove) mark remove-begin; qvm-remove -f $VM; mark remove-end ;;
esac
echo "$1 rc=$? $(cat /proc/uptime)"
