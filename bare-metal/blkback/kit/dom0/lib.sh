#!/usr/bin/env bash
# Sourced by every dom0 script of the kit. Kernel interfaces are reached through
# $PROC, $SYS and $TRACEFS so the dry run can point them at a fake tree.
set -euo pipefail

BB=${BB:-/root/bbkit}
STATE=${STATE:-/run/bbkit}
PROC=${PROC:-/proc}
SYS=${SYS:-/sys}
TRACEFS=${TRACEFS:-$SYS/kernel/tracing}
TIME_SCALE=${TIME_SCALE:-1}
PREFIX=${PREFIX:-bbtest}
KVER=${KVER:-$(uname -r)}
MODDIR=$BB/modules/$KVER
PARAMS=(max_buffer_pages max_persistent_grants persistent_grant_unused_seconds log_stats max_queues max_ring_page_order buffer_squeeze_duration_ms feature_persistent)
PROBLEM_RE='BUG:|WARNING:|Oops|general protection|unable to handle|refcount_t|list_add corruption|list_del corruption|hung task|blocked for more than|KASAN|KFENCE|UBSAN|possible circular locking|inconsistent lock state|sleeping function called from invalid context|schedule_timeout: wrong|refusing to freeze|Freezing.*failed|xen.blkback.*(error|fail)|blkback.*(error|fail)'
mkdir -p "$STATE"

ts() { date -u +%FT%T.%3NZ; }
log() { printf '%s %s\n' "$(ts)" "$*"; }
die() { log "FATAL: $*"; exit 1; }
nap() { sleep "$(awk -v s="$1" -v k="$TIME_SCALE" 'BEGIN { printf "%.3f", s * k }')"; }
uptime_s() { cut -d' ' -f1 "$PROC/uptime"; }
result() { echo "RESULT $TEST label=${LABEL:-} variant=$(module_variant) $*"; }

module_variant() {
	local ver taint
	[ -d "$SYS/module/xen_blkback" ] || { echo none; return; }
	ver=$(cat "$SYS/module/xen_blkback/version" 2> /dev/null || true)
	taint=$(cat "$SYS/module/xen_blkback/taint" 2> /dev/null || true)
	case $ver in
	bbkit-*) echo "${ver#bbkit-}" ;;
	'') [ -z "$taint" ] && echo distro || echo "unknown:taint=$taint" ;;
	*) echo "unknown:version=$ver" ;;
	esac
}

param_get() { cat "$SYS/module/xen_blkback/parameters/$1" 2>/dev/null || echo "-"; }
param_set() { echo "$2" > "$SYS/module/xen_blkback/parameters/$1"; }
save_params() {
	[ -s "$STATE/params.orig" ] && return 0
	[ "$(module_variant)" = distro ] || return 0
	local p
	for p in "${PARAMS[@]}"; do echo "$p $(param_get "$p")"; done > "$STATE/params.orig"
}

record_env() {
	echo "date=$(ts)"
	echo "label=${LABEL:-}"
	echo "kernel=$KVER"
	echo "module_variant=$(module_variant)"
	echo "module_version=$(cat "$SYS/module/xen_blkback/version" 2>/dev/null)"
	echo "module_taint=$(cat "$SYS/module/xen_blkback/taint" 2>/dev/null)"
	echo "kernel_tainted=$(cat "$PROC/sys/kernel/tainted")"
	local p
	for p in "${PARAMS[@]}"; do echo "param_$p=$(param_get "$p")"; done
	echo "dom0_vcpus=$(grep -c '^processor' "$PROC/cpuinfo")"
	echo "dom0_cmdline=$(cat "$PROC/cmdline")"
	xl info 2>/dev/null | sed -n 's/^\(xen_version\|xen_commandline\|nr_cpus\|cores_per_socket\|threads_per_core\|nr_nodes\|total_memory\|free_memory\)[[:space:]]*: /xl_\1=/p'
	rpm -q kernel kernel-latest xen-hypervisor qubes-core-dom0 2>/dev/null | sed 's/^/rpm=/'
}

dmesg_since() {
	dmesg 2>/dev/null | awk -v t0="$1" '{ s = $0; sub(/^\[ */, "", s); split(s, a, "]"); if (a[1] + 0 >= t0) print }'
}
problems() { grep -E "$PROBLEM_RE" "$1" || true; }

begin_test() {
	TEST=$1
	OUT=${OUT:?the driver sets OUT}
	mkdir -p "$OUT"
	echo "RUNNING $TEST" > "$OUT/STATUS"
	T0_UPTIME=$(uptime_s)
	[ -e "$STATE/kit-start" ] || touch "$STATE/kit-start"
	trap 'end_test $?' EXIT
	trap 'exit 143' TERM INT HUP
	record_env > "$OUT/env.txt" 2>&1 || true
	save_params
	log "test $TEST label=${LABEL:-} module=$(module_variant) out=$OUT"
}

end_test() {
	local rc=$1
	trap - EXIT
	set +e
	if declare -F test_cleanup > /dev/null; then
		log "cleanup"
		test_cleanup
	fi
	dmesg_since "$T0_UPTIME" > "$OUT/dmesg.txt"
	problems "$OUT/dmesg.txt" > "$OUT/kernel-problems.txt"
	log "kernel problem lines during the test: $(grep -c . "$OUT/kernel-problems.txt")"
	echo "$([ "$rc" = 0 ] && echo DONE || echo FAILED) rc=$rc" > "$OUT/STATUS"
	log "exit rc=$rc"
	exit "$rc"
}

list_rings() {
	local d comm ppid rest
	for d in "$PROC"/[0-9]*; do
		read -r comm 2> /dev/null < "$d/comm" || continue
		[[ $comm =~ ^([0-9]+)\.([a-z]+[a-z0-9]*)-([0-9]+)$ ]] || continue
		read -r _ _ _ ppid rest 2> /dev/null < "$d/stat" || continue
		[ "$ppid" = 2 ] || continue
		echo "${d##*/} ${BASH_REMATCH[1]} ${BASH_REMATCH[2]} ${BASH_REMATCH[3]}"
	done
}

snap_rings() {
	local f=$1 pid dom dev ring k v vol nv sched
	: > "$f"
	while read -r pid dom dev ring; do
		vol='' nv=''
		while IFS=$':\t ' read -r k v _; do
			case $k in
			voluntary_ctxt_switches) vol=$v ;;
			nonvoluntary_ctxt_switches) nv=$v ;;
			esac
		done 2> /dev/null < "$PROC/$pid/status" || continue
		read -r sched 2> /dev/null < "$PROC/$pid/schedstat" || sched="0 0 0"
		[ -n "$vol" ] && echo "$EPOCHREALTIME $pid $dom $dev $ring $vol $nv $sched" >> "$f"
	done < <(list_rings)
}

ring_count() { list_rings | awk -v d="${1:-}" -v v="${2:-}" '(d == "" || $2 == d) && (v == "" || $3 == v)' | wc -l; }

domains() { xl list 2> /dev/null | awk 'NR > 1 { print $2, $1, $4 }'; }
domid_of() { xl domid "$1" 2> /dev/null; }

snap_system() {
	cp "$PROC/stat" "$1.stat"
	cp "$PROC/interrupts" "$1.irq"
	cp "$PROC/meminfo" "$1.meminfo"
	xenpm get-cpuidle-states > "$1.cx" 2>&1 || echo "xenpm-failed rc=$?" >> "$1.cx"
}

measure_window() {
	local p=$1 secs=$2 xp
	domains > "$p.domains"
	snap_rings "$p.t0.rings"
	snap_system "$p.t0"
	xenpm start "$(awk -v s="$secs" -v k="$TIME_SCALE" 'BEGIN { printf "%d", s * k < 1 ? 1 : s * k }')" > "$p.xenpm-start.txt" 2>&1 &
	xp=$!
	nap "$secs"
	wait "$xp" || true
	snap_rings "$p.t1.rings"
	snap_system "$p.t1"
	awk 'FNR == NR { a[$2] = $6 + $7; t[$2] = $1; next } ($2 in a) { n++; s += ($6 + $7 - a[$2]) / ($1 - t[$2]) } END { printf "rings=%d mean_wakeups_per_s=%.3f\n", n, n ? s / n : 0 }' "$p.t0.rings" "$p.t1.rings"
}

ring_rate() {
	awk 'FNR == NR { a[$2] = $6 + $7; t[$2] = $1; next } ($2 in a) { n++; s += ($6 + $7 - a[$2]) / ($1 - t[$2]) } END { printf "%d %.3f", n, s }' "$1" "$2"
}

qube_exists() { qvm-check --quiet "$1" > /dev/null 2>&1; }
is_kit_qube() { [ "$(qvm-features "$1" bbkit 2> /dev/null || true)" = 1 ]; }
kit_qubes() {
	local q
	for q in $(qvm-ls --raw-list 2> /dev/null | grep -E "^$PREFIX-" || true); do
		is_kit_qube "$q" && echo "$q"
	done
	return 0
}
running_qubes() { qvm-ls --running --raw-list 2> /dev/null | grep -vx dom0 || true; }
qrun() { local vm=$1; shift; timeout "${QTIMEOUT:-900}" qvm-run --pass-io --no-gui --user root "$vm" "$*"; }

TEMPLATE=${TEMPLATE:-}
create_kit_qube() {
	local name=$1 vcpus=$2
	shift 2
	if qube_exists "$name"; then
		is_kit_qube "$name" || die "$name exists and was not created by this kit"
	else
		[ -n "$TEMPLATE" ] || TEMPLATE=$(qubes-prefs default_template)
		qvm-create --class AppVM --template "$TEMPLATE" --label gray "$@" "$name"
		qvm-features "$name" bbkit 1
		qvm-prefs "$name" netvm ''
		qvm-prefs "$name" memory "${QMEM:-600}"
		qvm-service "$name" meminfo-writer off
	fi
	if ! qvm-check --quiet --running "$name" > /dev/null 2>&1; then
		qvm-prefs "$name" vcpus "$vcpus"
	elif [ "$(qvm-prefs "$name" vcpus)" != "$vcpus" ]; then
		log "WARN: $name is running with $(qvm-prefs "$name" vcpus) vCPUs, wanted $vcpus"
	fi
}

start_and_wait() {
	local q
	for q in "$@"; do
		qvm-start --skip-if-running "$q" || die "qvm-start $q failed"
	done
	for q in "$@"; do
		timeout 300 qvm-run --pass-io --no-gui --user root "$q" true > /dev/null || die "$q: qrexec not ready"
	done
}

trace_begin() {
	local f ok=0
	[ -w "$TRACEFS/current_tracer" ] || { log "tracefs not writable at $TRACEFS: no function trace"; return 1; }
	if [ ! -s "$STATE/trace.saved" ]; then
		{
			echo "current_tracer $(cat "$TRACEFS/current_tracer")"
			echo "tracing_on $(cat "$TRACEFS/tracing_on")"
			[ -r "$TRACEFS/trace_clock" ] && echo "trace_clock $(sed -n 's/.*\[\([a-z0-9_-]*\)\].*/\1/p' "$TRACEFS/trace_clock")"
		} > "$STATE/trace.saved"
	fi
	echo nop > "$TRACEFS/current_tracer"
	[ -w "$TRACEFS/trace_clock" ] && echo boot > "$TRACEFS/trace_clock"
	: > "$TRACEFS/set_ftrace_filter"
	: > "$TRACEFS/trace"
	for f in "$@"; do
		if echo "$f" >> "$TRACEFS/set_ftrace_filter" 2> /dev/null; then
			ok=$((ok + 1))
		else
			log "trace: $f not traceable in this module/kernel (expected for patch-only functions on stock)"
		fi
	done
	[ "$ok" -gt 0 ] || { trace_restore; return 1; }
	echo function > "$TRACEFS/current_tracer"
	echo 1 > "$TRACEFS/tracing_on"
}

trace_end() {
	[ -s "$STATE/trace.saved" ] || return 0
	cat "$TRACEFS/trace" > "$1" 2> /dev/null || true
	trace_restore
}

trace_restore() {
	[ -s "$STATE/trace.saved" ] || return 0
	echo nop > "$TRACEFS/current_tracer"
	: > "$TRACEFS/set_ftrace_filter"
	: > "$TRACEFS/trace"
	awk '$1 == "tracing_on" { print $2 }' "$STATE/trace.saved" > "$TRACEFS/tracing_on"
	if grep -q '^trace_clock ' "$STATE/trace.saved"; then
		awk '$1 == "trace_clock" { print $2 }' "$STATE/trace.saved" > "$TRACEFS/trace_clock"
	fi
	rm -f "$STATE/trace.saved"
}

trace_count() { grep -c -E "[[:space:]]$2(\.[a-z0-9.]+)?[[:space:]]*<-|: $2(\.[a-z0-9.]+)? <-" "$1" 2> /dev/null || true; }
trace_times() { grep -E "[[:space:]]$2(\.[a-z0-9.]+)?[[:space:]]*<-|: $2(\.[a-z0-9.]+)? <-" "$1" 2> /dev/null | sed -n 's/.* \([0-9][0-9]*\.[0-9]*\): .*/\1/p'; }

loop_create() {
	local name=$1 mib=$2 f loop
	f=/var/tmp/bbkit-$name.img
	truncate -s "${mib}M" "$f"
	loop=$(losetup -f --show "$f")
	echo "${loop#/dev/} $f" >> "$STATE/loops"
	echo "${loop#/dev/}"
}

loop_remove() {
	local loop=$1 f
	f=$(awk -v l="$loop" '$1 == l { print $2 }' "$STATE/loops" 2> /dev/null | tail -1)
	losetup -d "/dev/$loop" 2> /dev/null || true
	[ -n "$f" ] && rm -f "$f"
	[ -f "$STATE/loops" ] && sed -i "/^$loop /d" "$STATE/loops"
	return 0
}

wait_dom0_block() {
	local i
	for i in $(seq 1 40); do
		qvm-block list dom0 2> /dev/null | grep -q "^dom0:$1 " && return 0
		nap 0.5
	done
	return 1
}

vbd_backends() { xenstore-ls -f /local/domain/0/backend/vbd 2> /dev/null | grep -c '/state = ' || true; }
blkback_refcnt() { awk '$1 == "xen_blkback" { print $3 }' "$PROC/modules"; }

stop_all_qubes() {
	local i q
	running_qubes > "$STATE/running-before-swap"
	log "shutting down $(wc -l < "$STATE/running-before-swap") running qubes: $(tr '\n' ' ' < "$STATE/running-before-swap")"
	qvm-shutdown --all --wait --timeout "${SHUTDOWN_TIMEOUT:-240}" || true
	for q in $(running_qubes); do
		log "still running after shutdown: $q, killing"
		qvm-kill "$q" || true
	done
	for i in $(seq 1 60); do
		[ "$(domains | wc -l)" -le 1 ] && [ "$(vbd_backends)" = 0 ] && [ "$(blkback_refcnt)" = 0 ] && return 0
		nap 1
	done
	log "domains: $(domains | tr '\n' ';') vbd backends: $(vbd_backends) refcnt: $(blkback_refcnt)"
	return 1
}

restart_qubes() {
	local q
	[ -s "$STATE/running-before-swap" ] || return 0
	while read -r q; do
		qvm-start --skip-if-running "$q" || log "WARN: $q did not start"
	done < "$STATE/running-before-swap"
}

load_variant() {
	local v=$1 opts
	if [ "$v" = distro ]; then
		modprobe xen_blkback
		return
	fi
	[ -f "$MODDIR/$v/xen-blkback.ko" ] || die "no $v module for $KVER in $MODDIR"
	opts=$(modprobe -c | awk '$1 == "options" && ($2 == "xen_blkback" || $2 == "xen-blkback") { for (i = 3; i <= NF; i++) printf "%s ", $i }')
	# shellcheck disable=SC2086
	insmod "$MODDIR/$v/xen-blkback.ko" $opts
}

swap_to() {
	local v=$1 i
	[ "$(module_variant)" = "$v" ] && { log "module already $v"; return 0; }
	if [ "$v" != distro ]; then
		[ "$(cat "$SYS/module/module/parameters/sig_enforce" 2> /dev/null || echo N)" = N ] ||
			die "module.sig_enforce=Y: unsigned modules cannot be loaded"
		(cd "$MODDIR" && grep " $v/xen-blkback.ko\$" SHA256SUMS | sha256sum -c --quiet) || die "$v module checksum mismatch"
	fi
	stop_all_qubes || { log "vbd backends still present, not unloading"; restart_qubes; return 1; }
	for i in 1 2 3 4 5; do
		rmmod xen_blkback && break
		[ "$i" = 5 ] && { log "rmmod failed"; restart_qubes; return 1; }
		nap 2
	done
	if ! load_variant "$v" || [ "$(module_variant)" != "$v" ]; then
		log "loading $v failed or wrong module loaded ($(module_variant)); restoring distro module"
		[ -d "$SYS/module/xen_blkback" ] && rmmod xen_blkback
		modprobe xen_blkback
		restart_qubes
		return 1
	fi
	log "loaded $v: version '$(cat "$SYS/module/xen_blkback/version" 2> /dev/null || true)' taint '$(cat "$SYS/module/xen_blkback/taint")'"
	restart_qubes
}
