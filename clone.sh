#!/bin/bash
# Fresh shallow clones of the current upstream default branches for the broad performance review.
cd /srv/qubes-lab/runs/perf-broad-20261208/src || exit 1
repos="qubes-core-admin qubes-core-admin-client qubes-core-admin-linux qubes-core-qrexec qubes-core-qubesdb
qubes-core-vchan-xen qubes-gui-daemon qubes-gui-common qubes-gui-agent-linux qubes-desktop-linux-manager
qubes-desktop-linux-menu qubes-manager qubes-desktop-linux-common qubes-vmm-xen qubes-linux-kernel
qubes-core-agent-linux qubes-linux-utils qubes-app-linux-img-converter qubes-notification-proxy
qubes-app-linux-input-proxy qubes-app-linux-usb-proxy qubes-meta-packages qubes-builder-rpm qubes-builder-debian
qubes-core-admin-addon-whonix qubes-mgmt-salt-dom0-virtual-machines qubes-vmm-xen-stubdom-linux qubes-core-libvirt
qubes-desktop-linux-xfce4-xfwm4 qubes-gui-agent-xen-hvm-stubdom qubes-linux-gbulb qubes-app-linux-tor qubes-mgmt-salt-base-config qubes-app-shutdown-idle"
for r in $repos; do
  if [ -d "$r/.git" ]; then (cd "$r" && git fetch -q --depth 50 origin && git reset -q --hard origin/HEAD) ; else
  git clone -q --depth 50 "https://github.com/QubesOS/$r.git" "$r" 2>&1 | tail -2; fi
  (cd "$r" 2>/dev/null && printf "%-40s %s %s %s\n" "$r" "$(git rev-parse --abbrev-ref HEAD)" "$(git rev-parse --short=12 HEAD)" "$(git log -1 --format=%cs)")
done > ../notes/upstream-commits.txt 2>&1
echo DONE >> ../notes/upstream-commits.txt
