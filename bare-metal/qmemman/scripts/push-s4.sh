set -u
R=/srv/qubes-lab/runs/perf2-bm-20261210/qmemman
cd $R/kit2 && bash -n act-s4.sh && sha256sum $(ls | grep -v SHA256SUMS) > SHA256SUMS
$R/bin/d0 'cat > /root/perf2bm-qm/bin/act-s4.sh && cat > /dev/null' < act-s4.sh
$R/bin/d0 'cat > /root/perf2bm-qm/bin/SHA256SUMS && cd /root/perf2bm-qm/bin && sha256sum -c --quiet SHA256SUMS && echo KIT_OK' < SHA256SUMS
