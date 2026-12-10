set -u
echo "== remove the s3b work directory (overlay, kit, runs) after the verified fetch"
[ -d /root/perf2bm-s3b ] && rm -rf /root/perf2bm-s3b && echo "removed /root/perf2bm-s3b"
if [ -e /root/perf2bm-s3b ]; then echo "s3b dir still present"; else echo "s3b dir absent"; fi; ls /root
echo "== restore receipt $(date -u +%FT%TZ)"
echo "-- qvm-ls"; qvm-ls
echo "-- qvm-ls --running"; qvm-ls --running
echo "-- xl list"; xl list
echo "-- qubes-qmemman"; systemctl is-active qubes-qmemman; p=$(systemctl show -p MainPID --value qubes-qmemman); echo "MainPID=$p cmdline=$(tr '\0' ' ' < /proc/$p/cmdline)"; echo "PYTHONPATH entries in environ: $(tr '\0' '\n' < /proc/$p/environ | grep -c '^PYTHONPATH=')"
echo "-- installed files"; sha256sum /usr/lib/python3.13/site-packages/qubes/qmemman/systemstate.py /usr/lib/python3.13/site-packages/qubes/qmemman/algo.py /usr/lib/python3.13/site-packages/qubes/tools/qmemmand.py /usr/bin/qmemmand /etc/qubes/qmemman.conf /usr/lib/systemd/system/qubes-qmemman.service
echo "-- rpm -V qubes-core-dom0"; rpm -V qubes-core-dom0; echo "rpm -V rc=$?"
echo "-- perf2bm units"; systemctl list-units --all --no-legend --plain 'perf2bm*' | wc -l; systemctl list-timers --all --no-legend 'perf2bm*' | wc -l
echo "-- perf2bm LVs"; lvs --noheadings -o lv_name qubes_dom0 | grep -c perf2bm
echo "-- features"; echo "dom0: $(qvm-features dom0 | wc -l) entries"; qvm-features default-dvm
echo "-- services"; systemctl is-active qubesd qubes-qrexec-policy-daemon xenstored xenconsoled virtxend qubes-db-dom0 lightdm 2>&1 | tr '\n' ' '; echo
echo "-- avail file"; cat /var/run/qubes/qmemman-avail-mem; echo; ls /var/run/qubes/ | grep -c 'qmemman-avail-mem.tmp'
echo "-- leftover temp files"; ls -d /root/perf2bm-s3b* /tmp/perf2bm* 2>&1 | head
