#!/bin/bash
# perf2b2-ac qvmtemplate live check, window W2-patched: patched tool (overlay through PYTHONPATH), run as the normal user.
# The template is installed under the throwaway name perf2b2-ac-d13min (--name) instead of debian-13-minimal (lab naming rule).
N=perf2b2-ac-d13min
echo "== W2-patched start $(date -u +%FT%TZ) as $(id -un)"
RPM=$(ls /var/tmp/qvmt-dl/qubes-template-debian-13-minimal-*.rpm); echo "RPM=$RPM"
: > /tmp/qvmt-shim/calls.log
time env PYTHONPATH=/tmp/qvmt-ab PATH=/tmp/qvmt-shim:$PATH qvm-template install --name $N --skip-start "$RPM"; echo "install exit $?"
echo "== calls.log: $(wc -l < /tmp/qvmt-shim/calls.log) lines"; cat /tmp/qvmt-shim/calls.log
echo "== root volume"
echo "pool=$(qvm-volume info $N:root pool) vid=$(qvm-volume info $N:root vid) size=$(qvm-volume info $N:root size)"
V=$(qvm-volume info $N:root vid)
ls -l /dev/$V; sudo blockdev --getsize64 /dev/$V
echo "== digest start $(date -u +%FT%TZ)"
sudo head -c 21474836480 /dev/$V | sha256sum
echo "== digest end $(date -u +%FT%TZ)"
echo "== start and print the Debian version"
qvm-start $N && qvm-run -p $N 'cat /etc/debian_version'; echo "start+run rc=$?"; qvm-shutdown --wait $N; echo "shutdown rc=$?"
qvm-ls $N 2>/dev/null | cat
echo "== W2-patched end $(date -u +%FT%TZ)"
