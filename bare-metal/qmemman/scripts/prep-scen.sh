#!/bin/bash
set -u
R=/srv/qubes-lab/runs/perf2-bm-20261210/qmemman
$R/bin/d0 'for i in $(seq 1 150); do grep -q SERIES_EXIT /root/perf2bm-qm/runs/series-2.log && ! systemctl is-active -q perf2bm-series-2 && break; sleep 2; done; echo "series2 wait loops=$i"; tail -2 /root/perf2bm-qm/runs/series-2.log' < /dev/null
tar -C $R/kit2 -cf - . | $R/bin/d0 "tar -C /root/perf2bm-qm/bin -xf - && chmod 755 /root/perf2bm-qm/bin/*.sh && cd /root/perf2bm-qm/bin && sha256sum -c --quiet SHA256SUMS && echo KIT_OK"
$R/bin/d0run 08-prep-scen < $R/scripts/prep-scen-d0.sh
