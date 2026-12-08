#!/bin/bash
# dom0 side of the single-qube blkback A/B test (see job.sh).  Only touches
# the throwaway qube pb-platform-1.  Results: /tmp/pb-platform/result.txt
set -u
VM=pb-platform-1
D=/tmp/pb-platform
CON=/var/log/xen/console/guest-$VM.log
log() { echo "### $(date -u +%FT%TZ) $*"; }
waitcon() {  # pattern timeout_s
    local i
    for i in $(seq 1 $(( $2 / 15 ))); do
        tail -c 200000 "$CON" | grep -a -q -E "$1" && return 0
        sleep 15
    done
    return 1
}
start_off=$(stat -c %s "$CON")
log "copy + start job in $VM"
tar cz -C "$D" thr-series.py job.sh xen-blkback-patched.ko |
    timeout 1800 qrexec-client -w 1200 -d "$VM" \
    "root:mkdir -p /root/pb && tar xz -C /root/pb && (setsid nohup bash /root/pb/job.sh </dev/null >/dev/null 2>&1 &) && echo job-started"
waitcon "PBJOB: loop ready" 1800 || { log "job did not get ready"; exit 1; }
sleep 5
log "attach $VM:loop0 to $VM"
qvm-block attach "$VM" "$VM:loop0"; log "attach rc=$?"
waitcon "PBJOB: (done|.*no ring threads|insmod FAILED)" 5400; log "wait rc=$?"
tail -c +"$start_off" "$CON" | grep -a -E "PBJOB|VBD Resize|xen-blkback|blkfront|Freezing|freezing|refusing|PM: |suspend debug|task:|blocked|xvdi|I/O error" |
    cut -c1-1000 > "$D/result.txt"
log "result lines: $(wc -l < "$D/result.txt")"
