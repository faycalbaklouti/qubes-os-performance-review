#!/usr/bin/env bash
# Usage: restore.sh   Returns dom0 to stock and prints a checklist. Safe to repeat.
set -euo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

OUT=${OUT:-$BB/results/$(date -u +%Y%m%dT%H%M%SZ)-restore}
mkdir -p "$OUT"
exec > >(tee "$OUT/log.txt") 2>&1
trap 'echo "HOST STOCK: NO (restore.sh stopped at line $LINENO)"' ERR
fails=0
check() {
	if [ "$2" = ok ]; then echo "PASS $1"; else echo "FAIL $1: $2"; fails=$((fails + 1)); fi
}

for u in $(systemctl list-units --plain --no-legend --all 'bbkit-*' 2> /dev/null | awk '{ print $1 }'); do
	[ "$u" = "${SELF_UNIT:-}" ] && continue
	log "stopping $u"
	systemctl stop "$u" || true
done

if [ -w "$SYS/power/pm_test" ] && ! grep -q '\[none\]' "$SYS/power/pm_test"; then
	log "pm_test was $(cat "$SYS/power/pm_test"), setting none"
	echo none > "$SYS/power/pm_test"
fi
trace_restore

for q in $(kit_qubes); do
	log "removing kit qube $q"
	qvm-shutdown --wait --timeout 60 "$q" 2> /dev/null || qvm-kill "$q" 2> /dev/null || true
	qvm-remove -f "$q" || log "WARN: qvm-remove $q failed"
done

if [ -s "$STATE/loops" ]; then
	while read -r loop _; do
		qvm-block list 2> /dev/null | awk -v d="dom0:$loop" '$1 == d && $3 != "" { print $3 }' | while read -r vm; do
			qvm-block detach "${vm%% *}" "dom0:$loop" || true
		done
		log "removing /dev/$loop"
		loop_remove "$loop"
	done < <(cat "$STATE/loops")
fi
for f in /var/tmp/bbkit-*.img; do
	[ -e "$f" ] || continue
	losetup -j "$f" | cut -d: -f1 | xargs -r -n1 losetup -d
	rm -f "$f"
done

if [ -e "$STATE/kit-start" ]; then
	live=" $(xl list 2> /dev/null | awk 'NR > 1 { printf "%s ", $2 }')"
	find /run/qubes -maxdepth 1 -name 'guid-booting.*' -newer "$STATE/kit-start" 2> /dev/null | while read -r f; do
		case $live in *" ${f##*.} "*) ;; *) rm -f "$f" ;; esac
	done
fi

v=$(module_variant)
if [ "$v" != distro ]; then
	log "module is $v, swapping back to the distro module (all qubes restart)"
	swap_to distro || log "swap back failed"
fi

if [ -s "$STATE/params.orig" ] && [ "$(module_variant)" = distro ]; then
	while read -r p val; do
		cur=$(param_get "$p")
		if [ "$cur" != "$val" ] && [ -w "$SYS/module/xen_blkback/parameters/$p" ]; then
			log "parameter $p: $cur -> $val"
			param_set "$p" "$val"
		fi
	done < "$STATE/params.orig"
fi

echo "== restore checklist ($(ts))"
v=$(module_variant)
check "xen_blkback is the signed distro module (now: $v, taint '$(cat "$SYS/module/xen_blkback/taint" 2> /dev/null)')" "$([ "$v" = distro ] && echo ok || echo "$v")"
if [ -s "$STATE/params.orig" ]; then
	diffs=$(while read -r p val; do [ "$(param_get "$p")" = "$val" ] || echo "$p=$(param_get "$p")(was $val)"; done < "$STATE/params.orig" | tr '\n' ' ')
	check "module parameters equal the values before the kit ran" "${diffs:-ok}"
else
	echo "INFO no saved parameters (kit never changed the module from distro in this boot)"
fi
if [ -r "$SYS/power/pm_test" ]; then
	check "pm_test is none" "$(grep -q '\[none\]' "$SYS/power/pm_test" && echo ok || cat "$SYS/power/pm_test")"
fi
if [ -r "$TRACEFS/current_tracer" ]; then
	check "ftrace: current_tracer nop, empty function filter" "$([ "$(cat "$TRACEFS/current_tracer")" = nop ] && ! grep -v '^#' "$TRACEFS/set_ftrace_filter" | grep -q . && echo ok || echo "tracer=$(cat "$TRACEFS/current_tracer") filter=$(grep -v '^#' "$TRACEFS/set_ftrace_filter" | head -3 | tr '\n' ' ')")"
fi
kq=$(kit_qubes | tr '\n' ' ')
check "no kit qubes ($PREFIX-*) left" "${kq:-ok}"
lf=$(find /var/tmp -maxdepth 1 -name 'bbkit-*.img' | tr '\n' ' ')
check "no kit loop devices or backing files" "$([ -z "$lf" ] && [ ! -s "$STATE/loops" ] && echo ok || echo "$lf")"
units=$(systemctl list-units --plain --no-legend 'bbkit-*' 2> /dev/null | awk '{ print $1 }' | grep -vx "${SELF_UNIT:-none}" | tr '\n' ' ' || true)
check "no other bbkit systemd units running" "${units:-ok}"
if [ -e "$STATE/kit-start" ]; then
	gb=$(find /run/qubes -maxdepth 1 -name 'guid-booting.*' -newer "$STATE/kit-start" 2> /dev/null | wc -l)
	check "no guid-booting files left by kit qubes in /run/qubes" "$([ "$gb" = 0 ] && echo ok || echo "$gb files")"
fi
rq=$(stat -c '%a %U:%G' /run/qubes 2> /dev/null || echo missing)
check "/run/qubes is 2770 root:qubes" "$([ "$rq" = "2770 root:qubes" ] && echo ok || echo "$rq")"
run=$(running_qubes | tr '\n' ' ')
check "no qube running besides dom0" "${run:-ok}"
kp=$(modinfo -n xen_blkback 2> /dev/null || true)
km=$([ -n "$kp" ] && rpm -qf "$kp" 2> /dev/null || true)
if [ -n "$km" ]; then
	kd=$(rpm -qf --qf '[%{FILENAMES} %{FILEDIGESTS}\n]' "$kp" | awk -v f="$kp" '$1 == f { print $2 }')
	check "on-disk $kp equals the $km digest" "$([ "$(sha256sum "$kp" | cut -d' ' -f1)" = "$kd" ] && ! rpm -V "$km" 2>&1 | grep -q 'xen-blkback' && echo ok || echo "sha256 $(sha256sum "$kp" | cut -c1-16) rpm $kd")"
	echo "INFO rpm -V $km (the kit never writes /lib/modules; depmod index files may show mtime-only changes from package installation):"
	rpm -V "$km" 2>&1 | sed 's/^/INFO   /' || true
fi
echo "INFO qvm-ls:"
qvm-ls --fields NAME,STATE,CLASS,LABEL,TEMPLATE,NETVM 2> /dev/null | sed 's/^/INFO   /'
echo "INFO xl list: $(xl list 2> /dev/null | awk 'NR > 1 { printf "%s(%s) ", $1, $2 }')"
echo "INFO xen_blkback: $(grep -w xen_blkback "$PROC/modules") parameters: $(for p in "${PARAMS[@]}"; do printf '%s=%s ' "$p" "$(param_get "$p")"; done)"
t=$(cat "$PROC/sys/kernel/tainted")
echo "INFO kernel taint mask $t; bits 4096 (O, out-of-tree) and 8192 (E, unsigned) stay set until the next reboot once a kit module was loaded: $(( (t & 4096) ? 1 : 0 ))/$(( (t & 8192) ? 1 : 0 ))"
if [ "$fails" = 0 ]; then
	echo "HOST STOCK: yes"
else
	echo "HOST STOCK: NO ($fails checks failed)"
	exit 1
fi
