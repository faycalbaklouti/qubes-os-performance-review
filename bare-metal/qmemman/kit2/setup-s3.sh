#!/bin/bash
# perf2bm scenario 3 (dom0): the overlay as in the main lane, 10 throwaway qubes (grower g, holders h1-h9), guest
# scripts and samplers, and a check whether qvm-prefs maxmem reaches a running qube.
set -u
Q=/root/perf2bm-qm; SP=/usr/lib/python3.13/site-packages
. $Q/bin/lib.sh
if [ -e $Q/overlay ]; then echo "overlay exists already"; exit 1; fi
mkdir -p $Q/overlay $Q/runs
cp -a $SP/qubes $Q/overlay/
find $Q/overlay/qubes -name __pycache__ -type d -prune -exec rm -rf {} +
for f in qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py; do cp -f $Q/patched-files/$f $Q/overlay/$f; done
echo "== overlay sha256"; (cd $Q/overlay && sha256sum qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py)
echo "== diff -rq installed vs overlay (only the 3 patched files expected)"; diff -rq -x __pycache__ $SP/qubes $Q/overlay/qubes
echo "== installed files"; sha256sum $SP/qubes/qmemman/systemstate.py $SP/qubes/tools/qmemmand.py /usr/bin/qmemmand /etc/qubes/qmemman.conf
PYTHONPATH=$Q/overlay python3 -c 'import qubes.qmemman.systemstate as s; print(s.__file__, s.MIN_SURPLUS_BALANCE_INTERVAL_S)'
python3 -c 'import qubes.qmemman.systemstate as s; print(s.__file__, hasattr(s, "MIN_SURPLUS_BALANCE_INTERVAL_S"))'
sed 's/^log-level = 30$/log-level = 20/' /etc/qubes/qmemman.conf > $Q/qmemman-info.conf
diff /etc/qubes/qmemman.conf $Q/qmemman-info.conf; sha256sum $Q/qmemman-info.conf
QS="g h1 h2 h3 h4 h5 h6 h7 h8 h9"
for n in $QS; do
  q=perf2bm-qm-$n
  qvm-create --class AppVM --template fedora-44-xfce --label red $q || exit 1
  qvm-prefs $q memory 400; qvm-prefs $q maxmem 4000; qvm-prefs $q vcpus 2; qvm-prefs $q netvm ''
  qvm-features $q perf2bm-throwaway 1
done
for n in $QS; do q=perf2bm-qm-$n; echo "$q memory=$(qvm-prefs $q memory) maxmem=$(qvm-prefs $q maxmem) vcpus=$(qvm-prefs $q vcpus) virt_mode=$(qvm-prefs $q virt_mode) netvm=$(qvm-prefs $q netvm)"; done
echo "qvm-start: $(timed qvm-start $(for n in $QS; do echo perf2bm-qm-$n; done))"
for n in $QS; do
  q=perf2bm-qm-$n
  qrun $q 'mkdir -p /home/user/perf2bm'
  for f in qsamp.py grow3g.py hold.py; do timeout 60 qvm-run -p -u root $q "cat > /home/user/perf2bm/$f" < $Q/bin/$f; done
  qrun $q 'cd /home/user/perf2bm && sha256sum qsamp.py grow3g.py hold.py | cut -c1-12 | tr "\n" " "; systemd-run -q --unit=perf2bm-qsamp python3 /home/user/perf2bm/qsamp.py; echo qsamp=$(systemctl is-active perf2bm-qsamp)' | sed "s/^/$q /"
done
echo "== does qvm-prefs maxmem reach a running qube? (perf2bm-qm-g)"
d=$(xl domid perf2bm-qm-g)
echo "before: maxmem=$(qvm-prefs perf2bm-qm-g maxmem) hotplug-max=$(xenstore-read /local/domain/$d/memory/hotplug-max) static-max=$(xenstore-read /local/domain/$d/memory/static-max)"
qvm-prefs perf2bm-qm-g maxmem 8000; echo "set rc=$?"
sleep 3
echo "after: maxmem=$(qvm-prefs perf2bm-qm-g maxmem) hotplug-max=$(xenstore-read /local/domain/$d/memory/hotplug-max) static-max=$(xenstore-read /local/domain/$d/memory/static-max)"
qvm-prefs perf2bm-qm-g maxmem 4000; echo "reset rc=$? maxmem=$(qvm-prefs perf2bm-qm-g maxmem)"
qvm-ls --running --raw-list | sort | tr '\n' ' '; echo
xl info | grep -E 'total_memory|free_memory'
