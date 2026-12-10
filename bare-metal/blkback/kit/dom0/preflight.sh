#!/usr/bin/env bash
# Usage: preflight.sh   Read-only checks; prints PASS/WARN/FAIL/INFO lines and READY: yes|no.
set -euo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

fails=0
pass() { echo "PASS $*"; }
warn() { echo "WARN $*"; }
fail() { echo "FAIL $*"; fails=$((fails + 1)); }
info() { echo "INFO $*"; }

info "dom0 kernel $KVER; Xen $(xl info 2> /dev/null | awk -F': ' '/^xen_version/ { print $2 }'); Xen cmdline: $(xl info 2> /dev/null | awk -F': ' '/^xen_commandline/ { print $2 }')"
info "packages: $(rpm -q kernel kernel-latest xen-hypervisor qubes-core-dom0 qubes-core-dom0-linux 2> /dev/null | tr '\n' ' ')"
info "enabled dom0 repos: $(awk -F= '/^\[/ { r = $0 } /^enabled *= *1/ { printf "%s ", r }' /etc/yum.repos.d/qubes-dom0.repo 2> /dev/null)"

if [ -d "$MODDIR" ]; then
	for v in stock p1 patched; do
		[ -f "$MODDIR/$v/xen-blkback.ko" ] || { fail "no $v module for $KVER in the kit (run build/rebuild.sh ${KVER%.x86_64})"; continue; }
	done
	(cd "$MODDIR" && sha256sum --quiet -c SHA256SUMS) && pass "kit module checksums" || fail "kit module checksums"
	dv=$(modinfo -F vermagic xen_blkback 2> /dev/null || true)
	kv=$(modinfo -F vermagic "$MODDIR/patched/xen-blkback.ko" 2> /dev/null || true)
	[ -n "$dv" ] && [ "$dv" = "$kv" ] && pass "vermagic of kit modules = installed module ($dv)" || fail "vermagic mismatch: installed '$dv' kit '$kv'"
else
	fail "kit has no modules for $KVER (run build/rebuild.sh ${KVER%.x86_64} on the build host, then push again)"
fi

se=$(cat "$SYS/module/module/parameters/sig_enforce" 2> /dev/null || echo N)
[ "$se" = N ] && pass "module.sig_enforce=N: unsigned modules load (kernel taints E)" || fail "module.sig_enforce=$se: unsigned kit modules cannot load"
ld=$(cat "$SYS/kernel/security/lockdown" 2> /dev/null || echo "[none]")
case $ld in *"[none]"*) pass "lockdown: none ($ld)" ;; *) fail "lockdown active ($ld): unsigned modules are refused" ;; esac
[ "$(cat "$PROC/sys/kernel/modules_disabled" 2> /dev/null || echo 0)" = 0 ] && pass "modules_disabled=0" || fail "kernel.modules_disabled=1"
if command -v getenforce > /dev/null; then
	se_mode=$(getenforce)
	[ "$se_mode" = Enforcing ] && warn "SELinux Enforcing: insmod from $BB may be denied (check ausearch -m avc)" || info "SELinux $se_mode"
fi
grep -q 'module.sig_enforce\|lockdown=\|ima_appraise' "$PROC/cmdline" && warn "dom0 cmdline has module policy options: $(cat "$PROC/cmdline")" || true

rq=$(stat -c '%a %U:%G' /run/qubes 2> /dev/null || echo missing)
[ "$rq" = "2770 root:qubes" ] && pass "/run/qubes is 2770 root:qubes" || fail "/run/qubes is '$rq', expected 2770 root:qubes (qube starts fail otherwise)"
others=$(running_qubes | tr '\n' ' ')
[ -z "$others" ] && pass "no qube running besides dom0" || fail "qubes running besides dom0: $others (another lane may own the host)"
if systemctl list-unit-files perf2bm-tplupdate.service > /dev/null 2>&1; then
	tu=$(systemctl is-active perf2bm-tplupdate 2> /dev/null || true)
	[ "$tu" != active ] && [ "$tu" != activating ] && pass "template update service perf2bm-tplupdate not running ($tu)" || fail "template update service perf2bm-tplupdate is $tu"
fi
v=$(module_variant)
[ "$v" = distro ] && pass "xen_blkback loaded is the signed distro module" || warn "xen_blkback loaded is '$v' (run restore before a new A/B)"
info "xen_blkback parameters: $(for p in "${PARAMS[@]}"; do printf '%s=%s ' "$p" "$(param_get "$p")"; done)"
info "modprobe.d options for xen_blkback: $(modprobe -c 2> /dev/null | grep -E '^options xen[-_]blkback' | tr '\n' ' ' || true)"
info "modules-load.d entries: $(grep -l -E 'xen[-_]blkback' /usr/lib/modules-load.d/*.conf /etc/modules-load.d/*.conf 2> /dev/null | tr '\n' ' ' || true)"
if command -v lsinitrd > /dev/null && [ -f "/boot/initramfs-$KVER.img" ]; then
	info "initramfs has xen-blkback: $(lsinitrd "/boot/initramfs-$KVER.img" 2> /dev/null | grep -c 'xen-blkback' || true) entries (matters only for the boot-time override, not for the live swap)"
fi

srv=$(echo "${CLIENT_SSH:-}" | awk '{ print $3 }')
if [ -n "$srv" ]; then
	ifc=$(ip -o addr 2> /dev/null | awk -v a="$srv" '{ split($4, x, "/") } x[1] == a { print $2; exit }')
	if [ -n "$ifc" ] && [ -e "/sys/class/net/$ifc/device" ]; then
		pass "SSH reaches dom0 directly on physical NIC $ifc ($srv): swaps do not cut the control path"
	else
		warn "SSH server address $srv is not on a dom0 physical NIC (${ifc:-not a dom0 address}): the control path probably runs through a qube; each swap drops SSH until the qubes restart, and an unconfirmed swap rolls back by itself"
	fi
fi

nc=$(grep -c '^processor' "$PROC/cpuinfo")
[ "$nc" -ge 4 ] && pass "dom0 has $nc vCPUs (4-vCPU qubes get 4 rings per disk)" || warn "dom0 has $nc vCPUs: blkback max_queues=$nc, so no 4-ring disks"
if xenpm get-cpuidle-states 0 > /dev/null 2>&1; then
	pass "xenpm C-state data available: $(xenpm get-cpuidle-states 0 | awk '/total C-states/ { print $NF " C-states" } /^pc[0-9]/ { printf " %s", $1 }')"
else
	warn "xenpm get-cpuidle-states failed: no C-state residency (Xen cpuidle off or max_cstate=0?)"
fi
if [ -w "$TRACEFS/current_tracer" ] && grep -qw function "$TRACEFS/available_tracers" 2> /dev/null; then
	pass "ftrace function tracer available (unmap/kick timing in tests c and f)"
else
	warn "no writable function tracer at $TRACEFS: tests c and f report counts without unmap timing"
fi
[ "$(cat "$TRACEFS/current_tracer" 2> /dev/null || echo nop)" = nop ] || warn "ftrace already in use (current_tracer=$(cat "$TRACEFS/current_tracer")); the kit would reset it"
if [ -r "$SYS/power/pm_test" ] && grep -qw freeze "$SYS/power/state" 2> /dev/null; then
	pass "pm_test ($(cat "$SYS/power/pm_test")) and 'freeze' in /sys/power/state: freezer test (g) possible"
else
	warn "no pm_test or no 'freeze' state: freezer test (g) not possible"
fi

ma=$(awk '/^MemAvailable/ { print int($2 / 1024) }' "$PROC/meminfo")
xf=$(xl info 2> /dev/null | awk -F': ' '/^free_memory/ { print $2 }')
info "dom0 MemAvailable ${ma} MiB; Xen free memory ${xf:-?} MiB"
[ "${xf:-0}" -ge 9000 ] && pass "Xen free memory >= 9000 MiB for 20 x 400 MiB test qubes" || warn "Xen free memory ${xf:-?} MiB: fewer or smaller test qubes may be needed (--qubes, QMEM)"
dt=$(qubes-prefs default_template 2> /dev/null || true)
[ -n "$dt" ] && pass "default template: $dt" || fail "no default template"
[ -e /var/lib/qubes/vm-kernels/pvgrub2-pvh ] && info "pvgrub2-pvh kernel present (test e hand-over possible if the template has an in-VM kernel)" || info "no pvgrub2-pvh in /var/lib/qubes/vm-kernels (test e runs the HVM/stubdomain part only)"
left=$(kit_qubes | tr '\n' ' ')
[ -z "$left" ] && pass "no leftover kit qubes" || warn "leftover kit qubes: $left (restore removes them)"
info "running qubes: $(running_qubes | tr '\n' ' ')"
snap_rings "$STATE/pre.t0"
nap 5
snap_rings "$STATE/pre.t1"
read -r n s <<< "$(ring_rate "$STATE/pre.t0" "$STATE/pre.t1")"
info "blkback ring threads now: $n, total wake-ups/s over 5 s: $s"
info "S3: /sys/power/state=[$(cat "$SYS/power/state" 2> /dev/null)] mem_sleep=[$(cat "$SYS/power/mem_sleep" 2> /dev/null)] (details: test h)"
echo "READY: $([ "$fails" = 0 ] && echo yes || echo "no ($fails FAIL)")"
[ "$fails" = 0 ]
