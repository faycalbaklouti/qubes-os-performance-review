#!/usr/bin/env bash
# (e) HVM qube with a stubdomain: start/stop cycles; disposables; pvgrub2-pvh hand-over when available.
# Usage: t-e-hvm-pvgrub.sh --label L [--cycles 3]
# HVM: the stubdomain ($Q-dm) and the HVM guest each get their own vbd rings;
# after shutdown no ring thread and no backend node of either may remain.
# pvgrub: GRUB's PV disk driver connects first (1 ring), then the in-VM Linux
# reconnects the same vbd with more rings; a 0.2 s sampler records the hand-over.
set -euo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

CYCLES=3 LABEL=
while [ $# -gt 0 ]; do
	case $1 in
	--label) LABEL=$2 ;;
	--cycles) CYCLES=$2 ;;
	*) die "unknown option $1" ;;
	esac
	shift 2
done
begin_test hvm-pvgrub
sampler=
test_cleanup() { [ -n "$sampler" ] && kill "$sampler" 2> /dev/null || true; }

leftovers() {
	local d n=0
	for d in "$@"; do
		n=$((n + $(ring_count "$d") + $(xenstore-ls "/local/domain/0/backend/vbd/$d" 2> /dev/null | grep -c . || true)))
	done
	echo "$n"
}

H=$PREFIX-hvm
create_kit_qube "$H" 2
qvm-prefs "$H" virt_mode hvm
qvm-prefs "$H" memory 800
good=0
bad=0
for c in $(seq 1 "$CYCLES"); do
	start_and_wait "$H"
	hd=$(domid_of "$H")
	sd=$(domid_of "$H-dm" || true)
	hr=$(ring_count "$hd")
	sr=$( [ -n "$sd" ] && ring_count "$sd" || echo 0)
	io=$(qrun "$H" 'bash -s 16' < "$BB/qube/io-check.sh" | grep '^IO-RESULT' || echo "IO-RESULT missing")
	qvm-shutdown --wait --timeout 120 "$H"
	nap 3
	left=$(leftovers "$hd" ${sd:+"$sd"})
	if [ "$sr" -gt 0 ] && [ "$left" = 0 ] && [[ $io == *"bad=0"* ]]; then good=$((good + 1)); else bad=$((bad + 1)); fi
	log "HVM cycle $c: guest dom $hd rings=$hr, stubdomain dom ${sd:-none} rings=$sr, $io, leftovers after shutdown=$left"
done
result "part=hvm-stubdomain cycles=$CYCLES good=$good bad=$bad"

dvm=$(qubes-prefs default_dispvm 2> /dev/null || true)
if [ -n "$dvm" ]; then
	dgood=0
	dbad=0
	for c in $(seq 1 "$CYCLES"); do
		r0=$(ring_count)
		io=$(timeout 900 qvm-run --dispvm "$dvm" --pass-io --no-gui --user root 'bash -s 8' < "$BB/qube/io-check.sh" | grep '^IO-RESULT' || echo "IO-RESULT missing")
		nap 5
		r1=$(ring_count)
		if [ "$r0" = "$r1" ] && [[ $io == *"bad=0"* ]]; then dgood=$((dgood + 1)); else dbad=$((dbad + 1)); fi
		log "disposable cycle $c (from $dvm): $io; ring threads before $r0, after $r1"
	done
	result "part=disposable dvm_template=$dvm cycles=$CYCLES good=$dgood bad=$dbad"
else
	result "part=disposable status=SKIPPED reason=no-default_dispvm"
fi

P=$PREFIX-pvgrub
if [ ! -e /var/lib/qubes/vm-kernels/pvgrub2-pvh ]; then
	result "part=pvgrub status=SKIPPED reason=no-/var/lib/qubes/vm-kernels/pvgrub2-pvh(install grub2-xen-pvh in dom0)"
	[ "$bad" = 0 ] && [ "${dbad:-0}" = 0 ]
	exit
fi
create_kit_qube "$P" 4
start_and_wait "$P"
invm=$(qrun "$P" 'ls /boot/vmlinuz-* 2>/dev/null | wc -l; ls /boot/grub2/grub.cfg /boot/grub/grub.cfg 2>/dev/null | wc -l' | tr '\n' ' ')
qvm-shutdown --wait --timeout 120 "$P"
read -r nk ng <<< "$invm"
if [ "${nk:-0}" = 0 ] || [ "${ng:-0}" = 0 ]; then
	result "part=pvgrub status=SKIPPED reason=template-$(qvm-prefs "$P" template)-has-no-in-VM-kernel-or-grub.cfg(kernels=$nk,grub.cfg=$ng)"
	[ "$bad" = 0 ] && [ "${dbad:-0}" = 0 ]
	exit
fi
qvm-prefs "$P" kernel pvgrub2-pvh
pgood=0
pbad=0
for c in $(seq 1 "$CYCLES"); do
	: > "$OUT/pvgrub-$c.samples"
	(
		while :; do
			d=$(domid_of "$P" || true)
			[ -n "$d" ] && echo "$EPOCHREALTIME $(list_rings | awk -v d="$d" '$2 == d { n[$3]++ } END { for (v in n) printf "%s:%d ", v, n[v] }')" >> "$OUT/pvgrub-$c.samples"
			sleep 0.2
		done
	) &
	sampler=$!
	start_and_wait "$P"
	nap 5
	kill "$sampler"
	sampler=
	pd=$(domid_of "$P")
	kern=$(qrun "$P" 'uname -r')
	io=$(qrun "$P" 'bash -s 16' < "$BB/qube/io-check.sh" | grep '^IO-RESULT' || echo "IO-RESULT missing")
	first=$(grep -m1 'xvda:' "$OUT/pvgrub-$c.samples" | grep -o 'xvda:[0-9]*' || echo none)
	last=$(tail -1 "$OUT/pvgrub-$c.samples" | grep -o 'xvda:[0-9]*' || echo none)
	qvm-shutdown --wait --timeout 120 "$P"
	nap 3
	left=$(leftovers "$pd")
	if [ "$first" != "$last" ] && [ "$left" = 0 ] && [[ $io == *"bad=0"* ]]; then pgood=$((pgood + 1)); else pbad=$((pbad + 1)); fi
	log "pvgrub cycle $c: in-VM kernel $kern, xvda rings first seen $first, at the end $last, $io, leftovers=$left"
done
result "part=pvgrub status=RUN cycles=$CYCLES good=$pgood bad=$pbad"
[ "$bad" = 0 ] && [ "${dbad:-0}" = 0 ] && [ "$pbad" = 0 ]
