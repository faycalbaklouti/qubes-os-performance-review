# s2 (throwaway qube): the request's lines, verbatim except the qube name. Lab rule: throwaway qubes are named
# perf2b2-*, so tw-live-test is perf2b2-tw-live-test everywhere (also in the LV name and the find path). Extras are marked.
: begin s2; date -u +%FT%T.%3NZ
cd ~/tw-live && . ./state.env
qvm-create --class AppVM --label red perf2b2-tw-live-test
: extra, not in the request: longer qrexec start timeout for this throwaway qube only, the nested lab starts qubes slowly
qvm-prefs perf2b2-tw-live-test qrexec_timeout 600
qvm-run --pass-io perf2b2-tw-live-test 'head -c 200M /dev/urandom > /home/user/rand && sync'; echo "write rc=$?"
: extra, not in the request: show the written file
qvm-run --pass-io perf2b2-tw-live-test 'ls -l /home/user/rand; df -h /rw'
qvm-shutdown --wait perf2b2-tw-live-test
P=$(qvm-volume info perf2b2-tw-live-test:private pool); qvm-pool info "$P"
D=$(qvm-pool info "$P" | awk '$1=="driver"{print $2}'); echo "driver=$D"
if [ "$D" = lvm_thin ]; then VG=$(qvm-pool info "$P" | awk '$1=="volume_group"{print $2}'); sudo lvchange -ay "$VG/vm-perf2b2-tw-live-test-private"; V=/dev/$VG/vm-perf2b2-tw-live-test-private; else V=$(sudo find /var/lib/qubes -path '*/appvms/perf2b2-tw-live-test/private.img' | head -1); fi; echo "V=$V"
: extra, not in the request: keep V for the later steps, show the volume and the qube state
echo "V=$V" >> state.env
qvm-volume info perf2b2-tw-live-test:private
sudo lvs -o lv_name,lv_size,data_percent,lv_attr qubes_dom0 | grep -e LV -e perf2b2
qvm-ls --raw-data --fields NAME,STATE perf2b2-tw-live-test
: end s2; date -u +%FT%T.%3NZ
