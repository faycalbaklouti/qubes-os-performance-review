# sourced by PX2 e2e scripts (each run inside flock /root/e2e/LOCK)
P=/root/e2e/PX2; R=$P/rpms; ST=/root/e2e/L1/pkgs/stock; W=/var/tmp/e2e-px2
log(){ echo "[$(date -u +%H:%M:%S)] $*"; }
wait_qubesd(){ for i in $(seq 120); do qvm-ls --raw-list >/dev/null 2>&1 && return 0; sleep 1; done; log "qubesd NOT answering"; return 1; }
dmcheck(){ local s; s=$(dmsetup info -c --noheadings -o name,attr 2>/dev/null | awk '$2 ~ /s/'); if [ -n "$s" ]; then log "WARNING suspended dm devices: $s"; else log "dmsetup: no suspended devices"; fi; }
restart_qubesd(){ dmcheck; systemctl restart qubesd; wait_qubesd; dmcheck; log "qubesd=$(systemctl is-active qubesd) qmemman=$(systemctl is-active qubes-qmemman)"; }
rpmi(){ log "rpm -Uvh $*"; echo "$(date -u +%FT%TZ) PX2 swap: rpm -Uvh $(for a in "$@"; do basename -- "$a"; done | tr '\n' ' ')" >> /root/e2e/SWAP.log; rpm -Uvh --oldpackage --replacepkgs "$@" 2>&1 | grep -v '^\s*$' | tail -4; }
versions(){
  log "boot_id: $(cat /proc/sys/kernel/random/boot_id); hostname: $(hostname)"
  log "KSM in dom0: run=$(cat /sys/kernel/mm/ksm/run) pages_shared=$(cat /sys/kernel/mm/ksm/pages_shared) full_scans=$(cat /sys/kernel/mm/ksm/full_scans); Xen: $(xl info | awk '/xen_version/{print $3}'); dom0 $(uname -r); $(cat /etc/qubes-release); $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2-)"
  log "packages: $(rpm -q qubes-core-dom0 python3-qubesadmin qubes-core-admin-client qubes-desktop-linux-common qubes-menus qubes-core-qrexec-dom0 rpm tar | tr '\n' ' ')"
  log "running domains: $(xl list | tail -n +2 | wc -l); load: $(cut -d' ' -f1-3 /proc/loadavg)"
}
