
date -u +%FT%TZ
timeout 400 dnf5 --setopt=reposdir=/etc/yum.repos.d --enablerepo=qubes-dom0-security-testing --setopt=fedora.skip_if_unavailable=True --setopt=updates.skip_if_unavailable=True --refresh -q check-upgrade > /root/perf2bm-qm-freshness.txt 2>&1; rc=$?
echo "check-upgrade rc=$rc (0 = nothing newer, 100 = updates available)"; head -40 /root/perf2bm-qm-freshness.txt; rm -f /root/perf2bm-qm-freshness.txt
timeout 200 dnf5 --setopt=reposdir=/etc/yum.repos.d --enablerepo=qubes-dom0-security-testing --setopt=fedora.skip_if_unavailable=True --setopt=updates.skip_if_unavailable=True -q list --available qubes-core-dom0 xen-hypervisor 2>&1 | tail -6
rpm -q qubes-core-dom0 xen-hypervisor kernel | tail -3
