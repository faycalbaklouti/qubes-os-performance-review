#!/usr/bin/env bash
# (b) Checksummed I/O in qubes through dom0's blkback, then the idle tail.
# Usage: t-b-io.sh --label L [--qubes "bbtest-01 bbtest-02 bbtest-03"] [--mib 64] [--tail 120]
set -euo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

QS="$PREFIX-01 $PREFIX-02 $PREFIX-03" MIB=64 TAIL=120 LABEL=
while [ $# -gt 0 ]; do
	case $1 in
	--label) LABEL=$2 ;;
	--qubes) QS=$2 ;;
	--mib) MIB=$2 ;;
	--tail) TAIL=$2 ;;
	*) die "unknown option $1" ;;
	esac
	shift 2
done
begin_test io
read -r -a qs <<< "$QS"
for q in "${qs[@]}"; do create_kit_qube "$q" "$([ "$q" = "$PREFIX-01" ] && echo 4 || echo 1)"; done
start_and_wait "${qs[@]}"
doms=$(for q in "${qs[@]}"; do domid_of "$q"; done | tr '\n' ' ')

snap_rings "$OUT/io.t0.rings"
for q in "${qs[@]}"; do
	(rc=0; qrun "$q" "bash -s $MIB" < "$BB/qube/io-check.sh" > "$OUT/io-$q.txt" 2>&1 || rc=$?; echo "rc=$rc" >> "$OUT/io-$q.txt") &
done
wait
snap_rings "$OUT/io.t1.rings"
ok=$(cat "$OUT"/io-*.txt | sed -n 's/^IO-RESULT ok=\([0-9]*\).*/\1/p' | paste -sd+ | bc)
bad=$(cat "$OUT"/io-*.txt | sed -n 's/^IO-RESULT ok=[0-9]* bad=\([0-9]*\).*/\1/p' | paste -sd+ | bc)
nres=$(cat "$OUT"/io-*.txt | grep -c '^IO-RESULT' || true)
active=$(awk -v doms=" $doms " 'FNR == NR { a[$2] = $6 + $7; next } index(doms, " " $3 " ") && $4 == "xvdb" { n++; if ($6 + $7 > a[$2]) act++ } END { printf "%d/%d", act, n }' "$OUT/io.t0.rings" "$OUT/io.t1.rings")
log "I/O: $nres of ${#qs[@]} qubes reported, ok=$ok bad=$bad; xvdb rings with traffic: $active"

tail_series=
for k in $(seq 1 $((TAIL / 10))); do
	snap_rings "$OUT/tail$k.t0.rings"
	nap 10
	snap_rings "$OUT/tail$k.t1.rings"
	w=$(awk -v doms=" $doms " 'FNR == NR { a[$2] = $6 + $7; next } index(doms, " " $3 " ") && ($2 in a) { s += $6 + $7 - a[$2] } END { print s + 0 }' "$OUT/tail$k.t0.rings" "$OUT/tail$k.t1.rings")
	tail_series="$tail_series${tail_series:+,}$w"
done
log "wake-ups of the I/O qubes' rings per 10 s after the I/O: $tail_series"
result "qubes=${#qs[@]} reported=$nres ok=${ok:-0} bad=${bad:-0} xvdb_rings_with_io=$active tail_wakeups_per_10s=$tail_series"
[ "$nres" = "${#qs[@]}" ] && [ "${bad:-1}" = 0 ]
