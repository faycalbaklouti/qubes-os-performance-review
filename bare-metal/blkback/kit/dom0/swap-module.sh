#!/usr/bin/env bash
# Usage: swap-module.sh <stock|p1|patched|distro> [confirm-timeout-s, default 900]
# Started detached by `bbkit <target> swap`: shuts down every qube (no vbd may
# stay bound, or rmmod fails), swaps xen_blkback, restarts the qubes that ran
# before, then waits for $STATE/confirm-<token>. Without confirmation (lost SSH
# path, broken module) it swaps back to the signed distro module by itself.
set -euo pipefail
# shellcheck source-path=SCRIPTDIR source=lib.sh
. "$(dirname "$0")/lib.sh"

v=${1:?variant: stock, p1, patched or distro}
timeout=${2:-900}
case $v in stock | p1 | patched | distro) ;; *) die "unknown variant $v" ;; esac

echo "swapping $v" > "$STATE/swap.state"
[ -e "$STATE/kit-start" ] || touch "$STATE/kit-start"
trap 'case $(cat "$STATE/swap.state") in active* | failed* | rolled-back*) ;; *) echo "failed $v (swap-module.sh exited early, now=$(module_variant))" > "$STATE/swap.state" ;; esac' EXIT
save_params
if ! swap_to "$v"; then
	echo "failed $v now=$(module_variant)" > "$STATE/swap.state"
	exit 1
fi
if [ "$v" = distro ] || [ "$timeout" = 0 ]; then
	echo "active $v" > "$STATE/swap.state"
	exit 0
fi
token=$(date +%s%N)
echo "await-confirm $v $token" > "$STATE/swap.state"
log "waiting up to ${timeout}s for $STATE/confirm-$token"
for ((i = 0; i < timeout; i += 2)); do
	if [ -e "$STATE/confirm-$token" ]; then
		rm -f "$STATE/confirm-$token"
		echo "active $v" > "$STATE/swap.state"
		log "confirmed: $v stays loaded"
		exit 0
	fi
	sleep 2
done
log "no confirmation within ${timeout}s: rolling back to the distro module"
swap_to distro || true
echo "rolled-back $v now=$(module_variant)" > "$STATE/swap.state"
exit 3
