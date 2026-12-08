# Natural path: does a qube that shuts down with the mic attached still report mic "Attached" while halted?
N=pb-verify-1
att() { python3 -c "import qubesadmin,sys; print(repr(qubesadmin.Qubes().qubesd_call('$N','admin.vm.device.mic.Attached')))"; }
echo "mic list before: $(qvm-device mic list 2>&1 | tr '\n' ';')"
used=$(python3 -c "import qubesadmin; a=qubesadmin.Qubes(); print(' '.join(v.name for v in a.domains if v.klass!='AdminVM' and a.qubesd_call(v.name,'admin.vm.device.mic.Attached').strip()))"); if [ -n "$used" ]; then echo "mic already attached to: $used; abort"; exit 0; fi
qvm-check -q $N 2>/dev/null && { echo "exists already; abort"; exit 0; }
qvm-create --class AppVM --label red --property memory=400 --property maxmem=1500 --property netvm= --property qrexec_timeout=400 $N || exit 1
t0=$(date +%s); timeout 420 qvm-start $N; echo "start rc=$? in $(( $(date +%s)-t0 )) s; state=$(qvm-ls --raw-data --fields STATE $N)"
if [ "$(qvm-ls --raw-data --fields STATE $N)" = Running ]; then
  qvm-device mic attach $N dom0:mic; echo "attach rc=$?"
  echo "running: key=$(qubesdb-read /audio-input-config/$N 2>&1) Attached=$(att)"
  t0=$(date +%s); timeout 300 qvm-shutdown --wait --timeout 240 $N; echo "shutdown rc=$? in $(( $(date +%s)-t0 )) s"
fi
[ "$(qvm-ls --raw-data --fields STATE $N)" = Halted ] || { qvm-kill $N; sleep 3; }
sleep 5
echo "after shutdown: state=$(qvm-ls --raw-data --fields STATE $N) key=$(qubesdb-read /audio-input-config/$N 2>&1) Attached=$(att)"
qvm-remove -f $N; echo "remove rc=$?"
qubesdb-rm /audio-input-config/$N 2>/dev/null; qubesdb-rm /audio-input/$N 2>/dev/null; qubesdb-rm /audio-input-request/$N 2>/dev/null
echo "cleanup: $(qvm-check $N 2>&1) key=$(qubesdb-read /audio-input-config/$N 2>&1)"
