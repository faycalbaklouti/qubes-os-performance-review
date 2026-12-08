# dom0 side: power off pb-startup-1 from inside, wait until halted, start it again
VM=pb-startup-1
qvm-run -u root --no-gui "$VM" 'systemctl poweroff' >/dev/null 2>&1
last=
for i in $(seq 1 120); do
    xl_state=$(xl list "$VM" 2>/dev/null | awk 'NR==2 {print $5}')
    q_state=$(qvm-ls --raw-data --fields STATE "$VM" 2>/dev/null)
    if [ "$xl_state/$q_state" != "$last" ]; then
        echo "t=$((i * 2))s xl=${xl_state:-gone} qubesd=$q_state"
        last="$xl_state/$q_state"
    fi
    [ "$q_state" = Halted ] && break
    sleep 2
done
if [ "$q_state" != Halted ]; then
    echo "not halted after 240 s, killing"
    qvm-kill "$VM"
    sleep 5
fi
t0=$(date +%s.%N)
qvm-start "$VM"
echo "qvm-start rc=$? $(echo "$(date +%s.%N) - $t0" | bc) s"
t0=$(date +%s.%N)
qvm-run -p --service "$VM" qubes.WaitForSession </dev/null
echo "qubes.WaitForSession right after qvm-start: rc=$? $(echo "$(date +%s.%N) - $t0" | bc) s"
