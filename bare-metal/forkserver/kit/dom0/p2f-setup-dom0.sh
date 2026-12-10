#!/bin/bash
# Creates the throwaway qubes for the perf2fork A/B, run in dom0 by kit/10-setup.sh.
# $SRC_TEMPLATE is only cloned. Every created qube carries the tag perf2fork.
#   $PREFIX-tpl-a / -b    template clones: a = stock files, b = patched files
#   $PREFIX-app-a / -b    AppVMs for scenario appvm
#   $PREFIX-dvm-a / -b    disposable templates with preload-dispvm-max=$PRELOAD_N
#   $PREFIX-cold-a / -b   disposable templates without preloading
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/p2f-common.sh"

out=$P2F_ROOT/setup
mkdir -p "$out"
p2f_x_detect || die "cannot open the dom0 X display (log in to the dom0 desktop)"

for arm in a b; do
    for kind in tpl app dvm cold; do
        if qvm-check --quiet "$PREFIX-$kind-$arm" 2>/dev/null; then
            die "$PREFIX-$kind-$arm already exists; run 90-restore.sh first"
        fi
    done
done

for arm in a b; do
    tpl=$PREFIX-tpl-$arm
    log "cloning $SRC_TEMPLATE to $tpl"
    qvm-clone "$SRC_TEMPLATE" "$tpl"
    p2f_tag "$tpl"
    log "installing arm $arm into $tpl"
    qvm-start "$tpl"
    if ! tar -C "$P2F_ROOT" -cf - guest overlay |
        qvm-run --pass-io --no-gui -u root "$tpl" \
            "rm -rf /root/p2f && mkdir -p /root/p2f && tar -C /root/p2f -xf - && P2F_NO_TRACE=$NO_TRACE bash /root/p2f/guest/install-in-template.sh $arm" \
            > "$out/install-$arm.log" 2>&1; then
        cat "$out/install-$arm.log" >&2
        die "installing arm $arm into $tpl failed"
    fi
    qvm-run --pass-io --no-gui -u root "$tpl" 'cat /usr/lib/perf2fork/MANIFEST' > "$out/manifest-$arm.txt"
    qvm-shutdown --wait --timeout 180 "$tpl"
done

for arm in a b; do
    for kind in app dvm cold; do
        vm=$PREFIX-$kind-$arm
        log "creating $vm"
        qvm-create --class AppVM --template "$PREFIX-tpl-$arm" --label gray "$vm"
        p2f_tag "$vm"
        qvm-prefs "$vm" netvm "$NETVM"
        qvm-prefs "$vm" vcpus "$VCPUS"
        qvm-prefs "$vm" memory "$MEMORY"
        qvm-prefs "$vm" maxmem "$MAXMEM"
        qvm-prefs "$vm" include_in_backups False
        if [[ $kind != app ]]; then
            qvm-prefs "$vm" template_for_dispvms True
        fi
    done
done

# The first boot fills the private volume (home skeleton); for dvm/cold that
# volume is what every disposable starts from. Opening the probe once also
# proves that the probe window reaches dom0 before anything is measured.
for arm in a b; do
    for kind in app dvm cold; do
        vm=$PREFIX-$kind-$arm
        log "warm-up boot of $vm"
        wdir=$out/warmup-$vm
        rm -rf "$wdir"
        mkdir -p "$wdir"
        p2f_watch_start "^$vm\$" "$wdir"
        qvm-start "$vm"
        qvm-run --service -- "$vm" "qubes.StartApp+$PROBE_APP"
        p2f_watch_wait
        [[ $(cat "$wdir/win_vm") == "$vm" ]] || die "probe window of $vm did not appear (see $wdir)"
        qvm-shutdown --wait --timeout 120 "$vm"
    done
done

for arm in a b; do
    qvm-features "$PREFIX-dvm-$arm" preload-dispvm-max "$PRELOAD_N"
done
for arm in a b; do
    python3 "$here/p2f-qwait.py" preload-ready "$PREFIX-dvm-$arm" --count "$PRELOAD_N" \
        --timeout "$PRELOAD_TIMEOUT" > "$out/preload-ready-$arm.json" ||
        die "preloads of $PREFIX-dvm-$arm not ready (see $out/preload-ready-$arm.json)"
done
date -u +%FT%TZ > "$out/setup-done"
log "setup done; manifests: $out/manifest-a.txt $out/manifest-b.txt"
