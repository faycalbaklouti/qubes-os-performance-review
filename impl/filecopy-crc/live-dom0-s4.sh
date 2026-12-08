#!/bin/bash
# Lab only, runs in the lab dom0 (as root over ssh). PRIMARY series (slicing-by-4 + 64 KiB).
# Live qubes.Filecopy runs between dom0
# and the throwaway qube pb-filecopy-crc-2, 16 MiB of random data on tmpfs at both ends.
# A: dom0 stock sender (qvm-copy-to-vm -> qfile-dom0-agent) -> qube receiver (setuid
#    qfile-unpacker), library swapped in the qube with a bind mount (setuid ignores
#    LD_LIBRARY_PATH).
# B: qube sender (qfile-agent with LD_LIBRARY_PATH, over qrexec qubes.VMShell)
#    -> dom0 stock receiver (qfile-dom0-unpacker), plumbed like qvm-copy-to-vm does.
# In both, the SENDER compares the receiver's CRC at the end ("checksum mismatch", exit 1).
set -u
VM=pb-filecopy-crc-2
S=/dev/shm/pb-fcrc
LIB=/usr/lib64/libqubes-rpc-filecopy.so.2
rm -rf $S; mkdir -p $S; chown user:user $S
qr() { qvm-run -u root -p --no-gui $VM "$1" </dev/null; }

echo "### $(date -u +%FT%TZ) dom0: $(rpm -q qubes-utils-libs qubes-core-dom0-linux qubes-core-qrexec | tr '\n' ' ')"
echo "### $VM: $(qr 'rpm -q qubes-utils-libs qubes-core-agent | tr "\n" " "; getenforce')"
qr 'M=/home/user/QubesIncoming; mkdir -p $M && chown user:user $M && mount -t tmpfs -o size=200m,mode=0700,uid=1000,gid=1000,fscontext=system_u:object_r:fs_t:s0,rootcontext=system_u:object_r:qubes_unpacked_file_t:s0 tmpfs $M && echo "QubesIncoming on tmpfs"'
qr 'D=/home/user/pb-fcrc-src; mkdir -p $D && mount -t tmpfs -o size=64m,uid=1000,gid=1000 tmpfs $D && head -c 16M /dev/urandom > $D/rnd && chown user:user $D/rnd && echo "qube source sha256 $(sha256sum < $D/rnd | cut -c1-16)"'
qr "for f in /opt/pb-fcrc/s4both/libqubes-rpc-filecopy.so.2 /opt/pb-fcrc/s4badcrc/libqubes-rpc-filecopy.so.2 $LIB; do echo \"\$(sha256sum < \$f | cut -c1-16) \$f\"; done"

head -c 16M /dev/urandom > $S/rnd
echo "dom0 source sha256 $(sha256sum < $S/rnd | cut -c1-16)"

echo "## A: dom0 stock sender (qvm-copy-to-vm) -> qube receiver (setuid qfile-unpacker)"
for v in stock s4both s4badcrc s4both; do
    [ $v != stock ] && qr "mount --bind /opt/pb-fcrc/$v/libqubes-rpc-filecopy.so.2 $LIB"
    t0=$(date +%s.%N)
    timeout 120 qvm-copy-to-vm $VM $S/rnd </dev/null >/dev/null 2>$S/err; rc=$?
    t1=$(date +%s.%N)
    out=$(qr "echo lib \$(sha256sum < $LIB | cut -c1-16), received \$(sha256sum < /home/user/QubesIncoming/dom0/rnd 2>/dev/null | cut -c1-16); rm -f /home/user/QubesIncoming/dom0/rnd; grep -q ' $LIB ' /proc/mounts && umount $LIB; true")
    printf 'receiver=%-8s qvm-copy-to-vm exit %d, %s, %.1f s; sender stderr: %s\n' $v $rc "$out" "$(awk -v a=$t0 -v b=$t1 "BEGIN{print b-a}")" "$(grep -v -i -E 'gtk-warning|^$' $S/err | tr '\n' ' ' | head -c 200)"
done

echo "## B: qube sender (qfile-agent) -> dom0 stock receiver (qfile-dom0-unpacker)"
mkfifo $S/resp
for v in stock s4both s4badcrc s4both; do
    rm -rf $S/recv
    env=""; [ $v != stock ] && env="LD_LIBRARY_PATH=/opt/pb-fcrc/$v "
    t0=$(date +%s.%N)
    timeout 120 qvm-run -p --no-gui $VM "cd /home/user/pb-fcrc-src && ${env}/usr/lib/qubes/qfile-agent -- rnd" <$S/resp 2>$S/err |
        timeout 120 /usr/libexec/qubes/qfile-dom0-unpacker user $S/recv >$S/resp
    st=("${PIPESTATUS[@]}")
    t1=$(date +%s.%N)
    printf 'sender=%-8s qfile-agent (via qvm-run) exit %d, dom0 qfile-dom0-unpacker exit %d, received %s, %.1f s; sender stderr: %s\n' \
        $v "${st[0]}" "${st[1]}" "$(sha256sum < $S/recv/rnd 2>/dev/null | cut -c1-16)" "$(awk -v a=$t0 -v b=$t1 "BEGIN{print b-a}")" \
        "$(grep -v -i -E 'gtk-warning|^$' $S/err | tr '\n' ' ' | head -c 200)"
done
rm -rf $S
