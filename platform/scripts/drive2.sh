#!/bin/bash
# dom0 side of the patched-blkback live test (see job2.sh).  Only touches the
# throwaway HVM qube pb-platform-2 and its own stubdomain.
set -u
VM=pb-platform-2
D=/tmp/pb-platform
CON=/var/log/xen/console/guest-$VM.log
DMCON=/var/log/xen/console/guest-$VM-dm.log
log() { echo "### $(date -u +%FT%TZ) $*"; }
waitcon() {  # pattern timeout_s
    local i
    for i in $(seq 1 $(( $2 / 15 ))); do
        tail -c 300000 "$CON" | grep -a -q -E "$1" && return 0
        sleep 15
    done
    return 1
}
con_off=$(stat -c %s "$CON"); dm_off=$(stat -c %s "$DMCON" 2>/dev/null || echo 0)
log "copy + start job2 in $VM"
tar cz -C "$D" thr-series.py job2.sh xen-blkback-patched.ko |
    timeout 2400 qrexec-client -w 1500 -d "$VM" \
    "root:mkdir -p /root/pb && tar xz -C /root/pb && (setsid nohup bash /root/pb/job2.sh </dev/null >/dev/null 2>&1 &) && echo job-started"
waitcon "PBJOB: loop ready" 2400 || { log "job did not get ready"; exit 1; }
DM=$(xl domid "$VM-dm")
log "stubdomain $VM-dm is domid $DM; attaching $VM:/dev/loop0 to it as xvdi"
xl block-attach "$DM" "format=raw,vdev=xvdi,access=rw,backend=$VM,script=/etc/xen/scripts/qubes-block,target=/dev/loop0"
log "attach rc=$?"
waitcon "PBJOB: (ready for detach|no ring threads|insmod FAILED)" 3600; log "wait rc=$?"
BE=$(xl domid "$VM")
log "backend xenstore sectors after resize: $(xenstore-read /local/domain/$BE/backend/vbd/$DM/51840/sectors 2>&1)"
xl block-detach "$DM" xvdi; log "detach rc=$?"
waitcon "PBJOB: (done|rmmod patched FAILED|still present)" 2400; log "wait2 rc=$?"
{
  echo "== $VM console (PBJOB and kernel lines)"
  tail -c +"$con_off" "$CON" | grep -a -E "PBJOB|VBD Resize|xen-blkback|xen_blkback|Freezing|freezing|refusing|PM: |suspend debug|task:|BUG|WARNING|Oops"
  echo "== $VM-dm console (stubdomain kernel lines about xvdi)"
  tail -c +"$dm_off" "$DMCON" | grep -a -E "xvdi|capacity|blkfront"
} | cut -c1-1000 > "$D/result2.txt"
log "result lines: $(wc -l < "$D/result2.txt")"
