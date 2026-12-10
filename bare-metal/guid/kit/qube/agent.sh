#!/bin/bash
# usage: agent.sh irq|status|stop|cont|kill|restart
# The qube's GUI agent (qubes-gui-agent.service, /usr/bin/qubes-gui). irq: its event-channel interrupts, that is
# the notifications dom0's qubes-guid sends it (summed over CPUs). stop/cont: SIGSTOP/SIGCONT of the agent
# process (it stops reading the vchan). kill: SIGKILL of the agent process only. restart: systemctl restart (the
# unit has no Restart=, so a killed agent stays dead until this).
set -euo pipefail
apid() {
    systemctl show -p MainPID --value qubes-gui-agent
}
case ${1:-status} in
    irq)
        p=$(apid)
        comm=$(cat "/proc/$p/comm" 2> /dev/null || echo qubes-gui)
        awk -v n="evtchn:$comm" -v p="$p" -v c="$comm" '
            NR == 1 {ncpu = NF; next}
            $NF == n {s = 0; for (i = 2; i <= ncpu + 1; i++) s += $i; total += s; irqs = irqs $1}
            END {printf "AGENTIRQ pid=%s comm=%s sum=%d irqs=%s\n", p, c, total, irqs}' "${INTERRUPTS:-/proc/interrupts}"
        ;;
    status)
        p=$(apid)
        echo "AGENT active=$(systemctl is-active qubes-gui-agent || true) pid=$p state=$(ps -o stat= -p "$p" 2> /dev/null | tr -d ' ' || echo -) xorg=$(pgrep -x Xorg | tr '\n' ' ')"
        ;;
    stop) kill -STOP "$(apid)" && echo "AGENT stopped pid=$(apid)" ;;
    cont) kill -CONT "$(apid)" && echo "AGENT continued pid=$(apid)" ;;
    kill)
        p=$(apid)
        kill -KILL "$p"
        echo "AGENT killed pid=$p"
        ;;
    restart)
        systemctl restart qubes-gui-agent
        echo "AGENT restarted pid=$(apid) active=$(systemctl is-active qubes-gui-agent || true)"
        ;;
    *)
        echo "usage: agent.sh irq|status|stop|cont|kill|restart" >&2
        exit 2
        ;;
esac
