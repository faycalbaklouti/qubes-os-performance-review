#!/bin/bash
# usage: restore.sh
# Leaves the qube stock: stops the test clients and any private Xorg :1, removes every bind mount over the
# driver, restarts qubes-gui-agent, and proves the new Xorg has the packaged driver loaded (sha256 of
# the mapped file equals the digest recorded in the RPM database).
set -euo pipefail
. /tmp/perf2bm/qube/common.sh
"$Q/workload.sh" stopall
"$Q/clients.sh" stop
if p=$(xorg_pid :1); then kill "$p"; fi
n=0
# lazy unmount: Xorg :0 still maps the mounted driver until the restart below (see swap-driver.sh)
while mountpoint -q "$DRV"; do umount -l "$DRV"; n=$((n + 1)); done
rm -f /run/systemd/system/qubes-gui-agent.service.d/zz-perf2bm.conf
systemctl daemon-reload
old=$(xorg_pid :0 || echo none)
systemctl restart qubes-gui-agent
new_xorg() {
    local p
    p=$(xorg_pid :0) && [ "$p" != "$old" ] && display_up :0
}
wait_for 180 "a new Xorg :0" new_xorg
XP=$(xorg_pid :0)
rpm_digest=$(rpm -q --qf '[%{FILENAMES} %{FILEDIGESTS}\n]' qubes-gui-agent | awk -v f="$DRV" '$1 == f {print $2}')
line=$("$Q/loaded-driver.sh" "$XP" "$DRV")
echo "$line"
loaded=$(sed -n 's/.* loaded_sha256=\([0-9a-f]*\) .*/\1/p' <<< "$line")
echo "RPMVERIFY $(rpm -V qubes-gui-agent | grep -c dummyqbs_drv || true) changed-file line(s) for the driver"
if [ "$loaded" = "$rpm_digest" ] && ! mountpoint -q "$DRV"; then
    echo "RESTORED unmounted=$n xorg_pid=$XP loaded_sha256=$loaded == rpm digest"
else
    echo "NOT-RESTORED loaded_sha256=$loaded rpm_digest=$rpm_digest bind_mounted=$(mountpoint -q "$DRV" && echo yes || echo no)"
    exit 1
fi
