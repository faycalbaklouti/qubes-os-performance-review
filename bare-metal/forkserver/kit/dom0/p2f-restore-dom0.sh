#!/bin/bash
# Removes everything the perf2fork kit created in dom0 (safe to run repeatedly).
# Only qubes named $PREFIX-{tpl,app,dvm,cold}-{a,b} that carry the perf2fork tag,
# and disposables based on them, are touched. Then checks $SRC_TEMPLATE.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/p2f-common.sh"

for arm in a b; do
    if p2f_is_ours "$PREFIX-dvm-$arm"; then
        log "stopping preloads of $PREFIX-dvm-$arm"
        qvm-features --unset "$PREFIX-dvm-$arm" preload-dispvm-max || true
    fi
done

disposables=$(qvm-ls --raw-data --fields NAME,CLASS,TEMPLATE |
    awk -F'|' -v re="^$PREFIX-(dvm|cold)-[ab]\$" '$2 == "DispVM" && $3 ~ re { print $1 }')
for vm in $disposables; do
    log "removing disposable $vm"
    qvm-kill "$vm" > /dev/null 2>&1 || true
    if ! python3 "$here/p2f-qwait.py" gone "$vm" --timeout 60 > /dev/null; then
        qvm-remove --force "$vm" || log "could not remove $vm"
    fi
done

for kind in app dvm cold tpl; do
    for arm in a b; do
        vm=$PREFIX-$kind-$arm
        qvm-check --quiet "$vm" 2>/dev/null || continue
        if ! p2f_is_ours "$vm"; then
            log "skipping $vm: it has no perf2fork tag, so this kit did not create it"
            continue
        fi
        p2f_ensure_halted "$vm"
        log "removing $vm"
        qvm-remove --force "$vm"
    done
done

left=$(qvm-ls --raw-list | grep -E "^$PREFIX-(tpl|app|dvm|cold)-[ab]$" || true)
if [[ -n $left ]]; then
    echo "RESTORE: qubes left behind: $(echo "$left" | tr '\n' ' ')"
    exit 1
fi

status=0
if [[ -f $P2F_ROOT/src-template-prefs.before ]]; then
    for what in prefs features; do
        if ! diff <(cat "$P2F_ROOT/src-template-$what.before") <(qvm-"$what" "$SRC_TEMPLATE") > "$P2F_ROOT/src-template-$what.diff"; then
            echo "RESTORE: $SRC_TEMPLATE $what changed since preflight, see $P2F_ROOT/src-template-$what.diff"
            status=1
        fi
    done
    if ! diff <(cat "$P2F_ROOT/src-template-root.before") <(qvm-volume info "$SRC_TEMPLATE:root" 2>&1) > "$P2F_ROOT/src-template-root.diff"; then
        echo "RESTORE: $SRC_TEMPLATE root volume info changed, see $P2F_ROOT/src-template-root.diff"
        status=1
    fi
else
    echo "RESTORE: no preflight snapshot of $SRC_TEMPLATE to compare with"
fi
((status == 0)) && echo "RESTORE: OK (all $PREFIX-* qubes removed, $SRC_TEMPLATE unchanged)"
exit "$status"
