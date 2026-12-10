#!/bin/bash
# perf2bm scenario 3 (AWS): collect the guest sampler logs, fetch them and the lane directory with sha256 checks,
# then restore the host and write the receipt. Stops before deleting anything in dom0 if a fetch fails.
set -u
R=<lab-run>/qmemman
cd $R
$R/bin/d0run s3-10-collect-guest < /dev/stdin <<'EOF'
bash /root/perf2bm-qm/bin/collect-guest.sh s3
EOF
out=$(bash kit2/fetch.sh guest-s3); echo "$out" | tee -a runs/FETCH-LOG-s3.txt
echo "$out" | grep -q "guest-s3 sha256=.* OK" || { echo "STOP: guest log fetch failed"; exit 1; }
out=$(bash scripts/final-fetch-s3.sh); echo "$out" | tee -a runs/FETCH-LOG-s3.txt
echo "$out" | grep -q FINAL_FETCH_OK || { echo "STOP: final fetch failed"; exit 1; }
$R/bin/d0run s3-11-restore1 < scripts/restore1-d0.sh
$R/bin/d0run s3-12-restore2-receipt < scripts/restore2-d0.sh
$R/bin/d0run s3-13-freshness < /dev/stdin <<'EOF'
timeout 400 dnf5 --setopt=reposdir=/etc/yum.repos.d --enablerepo=qubes-dom0-security-testing --setopt=fedora.skip_if_unavailable=True --setopt=updates.skip_if_unavailable=True --refresh -q check-upgrade > /root/perf2bm-fresh.txt 2>&1; echo "check-upgrade rc=$? (0 = nothing newer, 100 = updates)"; head -20 /root/perf2bm-fresh.txt; rm -f /root/perf2bm-fresh.txt
rpm -q qubes-core-dom0 xen-hypervisor kernel | tr '\n' ' '; echo; uname -r
EOF
echo "S3_END_DONE $(date -u +%FT%TZ)"
