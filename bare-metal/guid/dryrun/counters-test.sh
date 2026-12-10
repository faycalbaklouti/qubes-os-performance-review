#!/bin/bash
# Dry run of counters.py (fake /proc/interrupts next to a real process), irqs_named (lib.sh) and agent.sh irq.
set -uo pipefail
dry() {
    echo "DRY $1 $2: ${*:3}"
}
P=/tmp/fakeproc
rm -rf "$P"
mkdir -p "$P"
cat > "$P/interrupts" << 'EOF'
            CPU0       CPU1       CPU2       CPU3       CPU4       CPU5
   1:         12          0          0          0          0          0   IO-APIC    2-edge      timer
 120:        100         20          3          0          0          1  xen-dyn    -event     evtchn:qubes-guid
 121:          7          0          0          0          0          0  xen-dyn    -event     evtchn:qrexec-daemon
 122:         50          0          0          0          0          0  xen-dyn    -event     evtchn:qubes-guid
 130:          4          2          0          0          0          0  xen-dyn    -event     evtchn:qubes-gui
EOF
sleep 300 &
pid=$!
ln -s "/proc/$pid" "$P/$pid"
out=$(PROC=$P python3 /g/kit/dom0/counters.py "$pid" 120,122 before)
echo "    $out"
python3 - "$out" << 'EOF' && r=PASS || r=FAIL
import json, sys
s = json.loads(sys.argv[1])
assert s['irq'] == {'120': 124, '122': 50} and s['irq_sum'] == 174, s['irq']
p = s['proc']
for k in ('utime', 'stime', 'threads', 'vcs', 'nvcs', 'main_vcs', 'main_nvcs', 'run_ns', 'wait_ns', 'slices', 'syscr', 'syscw'):
    assert isinstance(p[k], int), k
assert s['alive'] and s['tck'] > 0
EOF
dry "$r" "counters.py: IRQ sums over 6 CPUs and the process counters" "irq_sum and 12 process fields"
kill "$pid"
out=$(PROC=$P python3 /g/kit/dom0/counters.py "$pid" 120 after)
grep -q '"alive": false' <<< "$out" && r=PASS || r=FAIL
dry "$r" "counters.py marks a vanished process alive=false" "$(cut -c1-120 <<< "$out")"
# shellcheck source=../kit/dom0/lib.sh
. /g/kit/dom0/lib.sh
got=$(irqs_named evtchn:qubes-guid "$P/interrupts" | tr '\n' ' ')
[ "$got" = "120 122 " ] && r=PASS || r=FAIL
dry "$r" "irqs_named evtchn:qubes-guid" "got '$got'"
mkdir -p /tmp/fakebin
printf '#!/bin/sh\necho %s\n' "$$" > /tmp/fakebin/systemctl
chmod 755 /tmp/fakebin/systemctl
comm=$(cat "/proc/$$/comm")
sed "s/evtchn:qubes-gui\$/evtchn:$comm/" "$P/interrupts" > "$P/interrupts.agent"
out=$(PATH=/tmp/fakebin:$PATH INTERRUPTS=$P/interrupts.agent bash /g/kit/qube/agent.sh irq)
[[ $out == "AGENTIRQ pid=$$ comm=$comm sum=6 irqs=130:" ]] && r=PASS || r=FAIL
dry "$r" "agent.sh irq sums the agent's evtchn line over all CPUs" "$out"
