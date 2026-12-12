#!/bin/bash
# sampler.sh <outfile> <max_seconds> : every 2 s, record host UTC time, every process whose command line
# contains dom0-exec (ps args, first 160 chars; mine carry the marker "# perf2b2-agentidle"), the qemu lab
# pid, and unix-socket entries of the lab's dom0-ssh socket. Read-only. Stops at max_seconds or when
# <outfile>.stop exists.
out=$1; max=$2; end=$(( $(date +%s) + max ))
while [ "$(date +%s)" -lt "$end" ] && [ ! -e "$out.stop" ]; do
  {
    echo "--- $(date -u +%FT%T.%3NZ)"
    ps -eo pid,etimes,args --no-headers | grep -E '[d]om0-exec' | cut -c1-160 | sed 's/^/exec: /'
    pgrep -f "qemu-system-x86_64 -name qubes" | sed 's/^/qemu_pid: /'
    ss -xpn 2>/dev/null | grep -F "dom0-ssh.sock" | cut -c1-200 | sed 's/^/ssh_sock: /'
  } >> "$out"
  sleep 2
done
echo "--- sampler end $(date -u +%FT%T.%3NZ)" >> "$out"
