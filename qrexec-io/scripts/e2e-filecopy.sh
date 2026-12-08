#!/bin/bash
# Lab only (dom0): dom0 -> pb-qrx-1 file copy through the real qubes.Filecopy service
# (qvm-copy-to-vm), receiving library stock vs patched (bind-mounted in the throwaway qube),
# destination ~/QubesIncoming on a tmpfs in the qube (no disk I/O). Sender (dom0) is stock.
set -u
VM=pb-qrx-1; SIZE_MIB=${1:-256}; ROUNDS=${2:-3}
mkdir -p /tmp/pbqrx && truncate -s ${SIZE_MIB}M /tmp/pbqrx/big
qvm-run -u root -p --no-gui $VM 'set -e
[ -f /tmp/qubes.Filecopy.orig ] || cp /etc/qubes-rpc/qubes.Filecopy /tmp/qubes.Filecopy.orig
cat > /etc/qubes-rpc/qubes.Filecopy <<"X"
#!/bin/bash
/usr/lib/qubes/qfile-unpacker "$@"
rc=$?
echo "rc=$rc children(user sys): $(times | tail -1)" >> /tmp/qrx-filecopy-times.log
exit $rc
X
chmod 755 /etc/qubes-rpc/qubes.Filecopy; rm -f /tmp/qrx-filecopy-times.log; echo wrapper-ok'
TIMEFORMAT='%R %U %S'
for r in $(seq $ROUNDS); do
  for v in stock both; do
    if [ $v = both ]; then
      qvm-run -u root -p --no-gui $VM 'mount --bind /opt/qrx/lib/v-both/libqubes-rpc-filecopy.so.2 /usr/lib64/libqubes-rpc-filecopy.so.2' >/dev/null
    fi
    t=$( { time qvm-copy-to-vm $VM /tmp/pbqrx/big >/dev/null 2>&1; } 2>&1 )
    rc=$?
    qvm-run -u root -p --no-gui $VM "ls -la /home/user/QubesIncoming/dom0/big 2>/dev/null | awk '{print \$5}'; rm -f /home/user/QubesIncoming/dom0/big; tail -1 /tmp/qrx-filecopy-times.log; grep -q ' /usr/lib64/libqubes-rpc-filecopy.so.2 ' /proc/mounts && umount /usr/lib64/libqubes-rpc-filecopy.so.2; true" > /tmp/pbqrx/q.out 2>&1
    read wall u s <<<"$t"
    got=$(sed -n 1p /tmp/pbqrx/q.out); qt=$(sed -n 2p /tmp/pbqrx/q.out)
    printf "%s round %d %-5s: %4d MiB in %6.2f s = %5.0f MB/s; dom0 CPU (qvm-run+qrexec-client+qfile-dom0-agent) %.2f s; qube unpacker: %s; size %s\n" \
      "$(date +%T)" $r $v $SIZE_MIB $wall $(echo "$SIZE_MIB*1.048576/$wall" | bc -l) $(echo "$u+$s" | bc -l) "$qt" "$got"
  done
done
rm -f /tmp/pbqrx/big
