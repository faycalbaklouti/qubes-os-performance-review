#!/bin/bash
# dom0 side. Throwaway qube only; removes it at the end.
set -u
VM=pb-verify-1
D=/tmp/pb-verify-fable-ivs
if qvm-check -q "$VM" 2>/dev/null; then echo "$VM already exists, not touching it"; exit 1; fi
cleanup() { qvm-kill "$VM" >/dev/null 2>&1; qvm-remove -f "$VM" 2>&1 | tail -1; echo "removed: $(qvm-check -q "$VM" 2>/dev/null && echo NO || echo yes)"; }
trap cleanup EXIT
qvm-clone --class StandaloneVM fedora-44-xfce "$VM" 2>&1 | tail -1
qvm-prefs "$VM" memory 400; qvm-prefs "$VM" maxmem 1500; qvm-prefs "$VM" netvm ''
echo "prefs: mem $(qvm-prefs $VM memory)/$(qvm-prefs $VM maxmem) netvm=$(qvm-prefs $VM netvm) virt=$(qvm-prefs $VM virt_mode) vcpus=$(qvm-prefs $VM vcpus)"
G() { qvm-run -p -u root --no-gui "$VM" "bash -s $1" < $D/edit.sh 2>&1; }
halt() { qvm-shutdown --wait --timeout 120 "$VM" 2>&1 | tail -1; }
boot() {
    local t0 t1 t2
    t0=$(date +%s.%N); qvm-start "$VM" || return 1; t1=$(date +%s.%N)
    qvm-run -p --service "$VM" qubes.WaitForSession </dev/null; t2=$(date +%s.%N)
    echo "dom0: qvm-start $(echo "$t1 - $t0" | bc) s, then qubes.WaitForSession returned after $(echo "$t2 - $t1" | bc) s (dom0 clock at return: $t2)"
    sleep 12
}
echo "===== boot 0: add timestamp marks"
qvm-start "$VM" && G marks; halt
echo "===== boot 1: BASELINE (unmodified gui-agent 4.3.21 logic + marks)"
boot && G collect
echo "===== apply fix 2"
G patch; halt
echo "===== boot 2: FIX 2 (foreground fork server + NotShowIn) + marks"
boot && G collect
halt
