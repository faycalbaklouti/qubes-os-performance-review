#!/usr/bin/env bash
# Runs inside the perf2bm-blkback-fakedom0 container (see dryrun/run-fake-dom0.sh):
# the real driver (BBKIT_TRANSPORT=local) and the real dom0 scripts against fakexen.py.
set -euo pipefail
export FAKE=/fake KIT=/kit KVER=6.18.64-1.qubes.fc41.x86_64
export PROC=/fake/proc SYS=/fake/sys TRACEFS=/fake/sys/kernel/tracing BB=/root/bbkit
export BBKIT_TRANSPORT=local POLL=2 RESULTS=/out/results
mkdir -p /fake-bin
for c in uname qvm-ls qvm-check qvm-create qvm-prefs qvm-features qvm-service qvm-start qvm-shutdown \
	qvm-kill qvm-remove qvm-run qubes-prefs xl xenpm xenstore-ls xenstore-read xenstore-list modprobe \
	insmod rmmod modinfo dmesg losetup systemd-run systemctl rpm ip; do
	ln -sf /kit/dryrun/fakedom0/fakexen.py "/fake-bin/$c"
done
if ! command -v taskset > /dev/null; then
	printf '#!/bin/sh\n[ "$1" = -c ] && shift 2\nexec "$@"\n' > /fake-bin/taskset
	chmod +x /fake-bin/taskset
	echo "NOTE: no taskset in the image; a pass-through stub drops CPU affinity in this dry run"
fi
export PATH=/fake-bin:$PATH
python3 /kit/dryrun/fakedom0/fakexen.py --init
python3 /kit/dryrun/fakedom0/fakexen.py --ticker &
B=/kit/kit/bin/bbkit
step() { echo; echo "===== $*"; }
rc=0
step "A/B (a) idle wake-ups via kit/run/a-idle-wakeups.sh"
/kit/kit/run/a-idle-wakeups.sh fake-dom0 --order "stock patched" -- --qubes 6 --quad 1 --vcpus 1 --windows 2 --secs 10 --settle 3 || rc=1
step "A/B (b) checksummed I/O via kit/run/b-io-checksums.sh"
/kit/kit/run/b-io-checksums.sh fake-dom0 --order "stock patched" -- --qubes "bbtest-01 bbtest-02" --mib 4 --tail 20 || rc=1
step "(h) S3 capability via kit/run/h-s3-check.sh"
/kit/kit/run/h-s3-check.sh fake-dom0 || rc=1
step "status after everything (expect distro module, no kit qubes)"
"$B" fake-dom0 status || rc=1
step "analysis"
python3 /kit/analysis/abtable.py /out/results || rc=1
echo "SCENARIO rc=$rc"
exit "$rc"
