
cat /root/perf2bm/template-update.sh; echo; grep -n 'enablerepo\|security-testing\|^Upgrad\|Transaction Summary\|Nothing to do' /root/perf2bm/template-update-fedora-44-xfce.log | head -20
echo "== prefs"; qubes-prefs 2>&1
echo "== default-dvm"; qvm-prefs default-dvm 2>&1 | egrep 'memory|maxmem|virt_mode|template |kernel |vcpus|netvm|template_for_dispvms|label'; qvm-features default-dvm
echo "== template"; qvm-prefs fedora-44-xfce 2>&1 | egrep 'memory|maxmem|virt_mode|kernel |vcpus'; qvm-features fedora-44-xfce
echo "== dom0 features"; qvm-features dom0
ls /var/lib/qubes/vm-kernels/; ls /var/run/qubes/ | head -30; cat /var/run/qubes/qmemman-avail-mem; echo
qvm-pool; lvs --units g qubes_dom0 2>/dev/null | head -12
