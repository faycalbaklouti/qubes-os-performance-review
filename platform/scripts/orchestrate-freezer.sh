#!/bin/bash
# Round-4 lab test of the separate freezer patch
# (patches/platform-linux-xen-blkback-halted-ring-freezable.patch), run from dom0.
# Fable's round-2 case S2 (verify-platform-fable-r2/orchestrate-r2.sh): a userspace
# frontend (ufront.py) publishes a bogus ring index, the backend ring thread halts, then
# pm_test=freezer runs in the backend qube. First with the stock module (control, expected:
# EBUSY after 20 s), then with stock + the one-line patch (platform/build/freezable-on-stock,
# expected: rc=0 and the ring still halted after the thaw). Only the throwaway qubes
# pb-platform-1 (backend) and pb-platform-2 (frontend); test data in tmpfs.
set -u
BE=pb-platform-1; FE=pb-platform-2
D=/tmp/pb-platform-fz
Q() { local vm=$1; shift; timeout 900 qrexec-client -w 600 -d "$vm" "root:bash -s" "$@"; }
log() { echo; echo "### $(date -u +%FT%TZ) $*"; }
dev=""
cleanup() {
    log "cleanup: removing $BE $FE"
    [ -n "$dev" ] && qvm-block detach "$FE" "$BE:$dev" 2>/dev/null
    qvm-kill "$FE" 2>/dev/null; qvm-kill "$BE" 2>/dev/null
    sleep 5
    qvm-remove -f "$FE" "$BE"
    echo "remaining pb-platform qubes: $(qvm-ls --raw-data --fields NAME | grep -c '^pb-platform')"
    log "cleanup done"
}
trap cleanup EXIT
problems() {   # $1 label
    Q "$BE" <<EOF
echo "--- backend kernel log, problem lines so far ($1):"
dmesg | grep -i -E "BUG:|WARNING:|Oops|refcount|hung task|unable to handle|general protection|KFENCE|schedule_timeout: wrong|list_add|list_del|corrupt|blkback.*(err|fail)" | tail -12
echo "--- end (taint=\$(cat /proc/sys/kernel/tainted))"
EOF
}
freezer() {  # $1 label
    Q "$BE" <<EOF
m0=\$(dmesg | wc -l)
echo freezer > /sys/power/pm_test
t0=\$(date +%s.%N); echo freeze > /sys/power/state; rc=\$?; t1=\$(date +%s.%N)
echo none > /sys/power/pm_test
echo "FREEZER $1: rc=\$rc elapsed=\$(awk -v a=\$t0 -v b=\$t1 'BEGIN{printf "%.2f", b-a}')s"
dmesg | tail -n +\$((m0+1)) | grep -i -E "Freezing|refusing|PM: suspend|suspend debug|task:|xen_blkif_schedule" | head -12
EOF
}
bogus() {    # $1 label
    log "$1: frontend sends a bogus ring index (req_prod +1000), the ring thread halts; then pm_test=freezer in the backend"
    Q "$FE" > "$D/bogus-fe-$1.txt" 2>&1 <<'EOF' &
python3 /root/pb/ufront.py bogus 45
EOF
    sleep 7
    Q "$BE" <<'EOF'
dmesg | grep -i "bogus ring" | tail -1
echo "ring threads: $(ps -eo stat,comm | awk '$2 ~ /^[0-9]+\.xvd/ {printf "%s(%s) ", $2, $1}')"
EOF
    freezer "$1"
    Q "$BE" <<'EOF'
for p in $(pgrep '^[0-9]+\.xvd'); do echo "after the freezer test: $(cat /proc/$p/comm) state=$(awk '{print $3}' /proc/$p/stat) wchan=$(cat /proc/$p/wchan)"; done
EOF
    wait
    grep -E "bogus:" "$D/bogus-fe-$1.txt"
}

mkdir -p "$D"
log "create throwaway qubes"
for vm in $BE $FE; do
    qvm-create --class AppVM --label red --template fedora-44-xfce "$vm" || exit 1
    qvm-prefs "$vm" memory 400; qvm-prefs "$vm" maxmem 1500; qvm-prefs "$vm" netvm ''
    qvm-prefs "$vm" qrexec_timeout 900
done
qvm-start "$BE" || exit 1
qvm-start "$FE" || exit 1
log "qubes started"; xl list | grep pb-platform

log "copy the patched module to $BE, the userspace frontend to $FE"
tar cz -C "$D" xen-blkback-freezable.ko |
    timeout 600 qrexec-client -w 600 -d "$BE" "root:mkdir -p /root/pb && tar xz -C /root/pb && sha256sum /root/pb/*.ko"
tar cz -C "$D" ufront.py |
    timeout 600 qrexec-client -w 600 -d "$FE" "root:mkdir -p /root/pb && tar xz -C /root/pb && sha256sum /root/pb/ufront.py"

log "backend setup (stock xen-blkback from the qube's modules.img)"
Q "$BE" <<'EOF'
uname -r; nproc
truncate -s 64M /tmp/pbdisk.img
losetup -f --show /tmp/pbdisk.img
modprobe xen_blkback 2>/dev/null
echo "stock srcversion $(cat /sys/module/xen_blkback/srcversion) taint=$(cat /proc/sys/kernel/tainted) pm_test levels: $(cat /sys/power/pm_test)"
EOF
Q "$FE" <<'EOF'
echo 0 > /sys/bus/xen/drivers_autoprobe; echo "frontend: xen bus autoprobe $(cat /sys/bus/xen/drivers_autoprobe) (blkfront will not bind; ufront.py drives the device)"
EOF
sleep 8
dev=$(qvm-block list "$BE" | awk -v b="$BE" '$1 ~ "^"b":loop" {split($1,a,":"); print a[2]; exit}')
[ -n "$dev" ] || { echo "no loop device exported"; qvm-block list "$BE"; exit 1; }

log "STOCK (control): attach $BE:$dev -> $FE"
qvm-block attach "$FE" "$BE:$dev" || exit 1
sleep 3
bogus S2-stock
problems after-stock
qvm-block detach "$FE" "$BE:$dev"; echo "detach rc=$?"
sleep 5

log "swap to stock + the freezer patch"
Q "$BE" <<'EOF'
for i in 1 2 3 4 5; do rmmod xen_blkback && { echo RMMOD_STOCK_OK; break; }; sleep 2; done
insmod /root/pb/xen-blkback-freezable.ko && echo INSMOD_FREEZABLE_OK
echo "patched srcversion $(cat /sys/module/xen_blkback/srcversion) taint=$(cat /proc/sys/kernel/tainted)"
EOF

log "PATCHED: attach $BE:$dev -> $FE"
qvm-block attach "$FE" "$BE:$dev" || exit 1
sleep 3
bogus S2-freezable
problems after-freezable

log "teardown, restore the stock module"
qvm-block detach "$FE" "$BE:$dev"; echo "detach rc=$?"; dev=""
sleep 3
Q "$BE" <<'EOF'
for i in 1 2 3 4 5; do rmmod xen_blkback && { echo RMMOD_FREEZABLE_OK; break; }; sleep 2; done
modprobe xen_blkback && echo "stock restored: $(cat /sys/module/xen_blkback/srcversion)"
losetup -d $(losetup -j /tmp/pbdisk.img | cut -d: -f1); rm -f /tmp/pbdisk.img
EOF
problems final
log done
