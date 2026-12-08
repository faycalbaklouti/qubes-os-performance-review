#!/bin/bash
# Lab only (dom0): stock dom0 sender (qfile-dom0-agent, old CRC code) -> receiver in the
# throwaway qube with the patched library (zlib CRC, 64 KiB buffer). The sender compares the
# receiver's CRC at the end, so exit code 0 means both CRC implementations agreed.
VM=pb-qrx-1
mkdir -p /tmp/pbqrx && head -c 16M /dev/urandom > /tmp/pbqrx/rnd && sha256sum /tmp/pbqrx/rnd | cut -c1-16
for v in both stock both; do
  [ $v = both ] && qvm-run -u root -p --no-gui $VM 'mount --bind /opt/qrx/lib/v-both/libqubes-rpc-filecopy.so.2 /usr/lib64/libqubes-rpc-filecopy.so.2' </dev/null >/dev/null
  qvm-copy-to-vm $VM /tmp/pbqrx/rnd </dev/null >/dev/null 2>/tmp/pbqrx/err; rc=$?
  out=$(qvm-run -u root -p --no-gui $VM "grep -c ' /usr/lib64/libqubes-rpc-filecopy.so.2 ' /proc/mounts; sha256sum /home/user/QubesIncoming/dom0/rnd | cut -c1-16; rm -f /home/user/QubesIncoming/dom0/rnd; grep -q ' /usr/lib64/libqubes-rpc-filecopy.so.2 ' /proc/mounts && umount /usr/lib64/libqubes-rpc-filecopy.so.2; true" </dev/null | tr '\n' ' ')
  echo "receiver=$v qvm-copy-to-vm exit=$rc (patched-lib-mounts sha256-prefix): $out $(head -c 200 /tmp/pbqrx/err)"
done
rm -f /tmp/pbqrx/rnd /tmp/pbqrx/err
