#!/bin/bash
# usage: swap-driver.sh stock|patched|installed
# Bind-mounts the chosen dummyqbs_drv.so over the installed one in this qube only (nothing on disk
# changes; a qube restart also undoes it), restarts qubes-gui-agent and so its Xorg, and checks the
# file the new Xorg has mapped.
set -euo pipefail
. /tmp/perf2bm/qube/common.sh
VARIANT=$1
case $VARIANT in
    stock | patched) SRC=$D/drivers/dummyqbs_drv.$VARIANT.so ;;
    installed) SRC= ;;
    *) echo "unknown variant $VARIANT" >&2; exit 2 ;;
esac
"$Q/workload.sh" stopall
"$Q/clients.sh" stop
# lazy unmount: the running Xorg :0 still maps the mounted driver (a plain umount fails with "target is busy");
# the restart below replaces that Xorg, and loaded-driver.sh then hashes the file the new Xorg really mapped
while mountpoint -q "$DRV"; do umount -l "$DRV"; done
[ -z "$SRC" ] || mount --bind "$SRC" "$DRV"
mkdir -p /run/systemd/system/qubes-gui-agent.service.d
printf '[Service]\nTimeoutStartSec=600\n' > /run/systemd/system/qubes-gui-agent.service.d/zz-perf2bm.conf
systemctl daemon-reload
old=$(xorg_pid :0 || echo none)
systemctl restart qubes-gui-agent
new_xorg() {
    local p
    p=$(xorg_pid :0) && [ "$p" != "$old" ] && display_up :0
}
wait_for 180 "a new Xorg :0 after restarting qubes-gui-agent" new_xorg
XP=$(xorg_pid :0)
echo "SWAP variant=$VARIANT old_xorg=$old new_xorg=$XP"
"$Q/loaded-driver.sh" "$XP" "${SRC:-$DRV}"
