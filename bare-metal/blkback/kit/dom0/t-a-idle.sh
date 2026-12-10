#!/usr/bin/env bash
# (a) Idle wake-ups per blkback ring thread and Xen C-state residency.
# Usage: t-a-idle.sh --label L [--qubes 20] [--quad 1] [--vcpus 1] [--windows 5]
#                    [--secs 60] [--settle 180] [--template T]
# Starts kit qubes $PREFIX-01.. ($quad of them with 4 vCPUs), waits for the boot
# I/O grants to expire, then takes $windows windows of $secs seconds. Per window:
# /proc/<pid>/{status,schedstat} of every ring thread, xenpm get-cpuidle-states,
# /proc/stat and /proc/interrupts at both ends, and `xenpm start` over the window.
set -euo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

NQ=20 QUAD=1 VCPUS=1 WINDOWS=5 SECS=60 SETTLE=180 LABEL=
while [ $# -gt 0 ]; do
	case $1 in
	--label) LABEL=$2 ;;
	--qubes) NQ=$2 ;;
	--quad) QUAD=$2 ;;
	--vcpus) VCPUS=$2 ;;
	--windows) WINDOWS=$2 ;;
	--secs) SECS=$2 ;;
	--settle) SETTLE=$2 ;;
	--template) TEMPLATE=$2 ;;
	*) die "unknown option $1" ;;
	esac
	shift 2
done
begin_test idle

names=()
for i in $(seq 1 "$NQ"); do
	n=$(printf '%s-%02d' "$PREFIX" "$i")
	names+=("$n")
	if [ "$i" -le "$QUAD" ]; then create_kit_qube "$n" 4; else create_kit_qube "$n" "$VCPUS"; fi
done
log "starting ${#names[@]} kit qubes ($QUAD with 4 vCPUs, the rest with $VCPUS)"
start_and_wait "${names[@]}"
xl info -n > "$OUT/xl-info-n.txt" 2>&1 || true
domains > "$OUT/domains.txt"
log "ring threads: $(ring_count); per domid: $(list_rings | awk '{ print $2 }' | sort -n | uniq -c | awk '{ printf "%s:%s ", $2, $1 }')"
log "settling ${SETTLE}s: unused persistent grants from boot I/O expire after 60 s"
nap "$SETTLE"
for w in $(seq 1 "$WINDOWS"); do
	log "window $w/$WINDOWS: $(measure_window "$OUT/w$w" "$SECS")"
done
summary=$(for w in $(seq 1 "$WINDOWS"); do
	awk 'FNR == NR { a[$2] = $6 + $7; t[$2] = $1; next } ($2 in a) { print ($6 + $7 - a[$2]) / ($1 - t[$2]) }' "$OUT/w$w.t0.rings" "$OUT/w$w.t1.rings"
done | sort -g | awk '{ v[NR] = $1; s += $1 } END { if (NR) printf "ring_windows=%d mean_wakeups_per_ring_s=%.3f median=%.3f max=%.3f", NR, s / NR, v[int((NR + 1) / 2)], v[NR] }')
result "rings=$(ring_count) $summary"
