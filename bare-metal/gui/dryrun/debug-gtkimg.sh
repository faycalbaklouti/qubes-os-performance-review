#!/bin/bash
# usage (inside a Fedora 44 container): debug-gtkimg.sh   runs kit/qube/gtkimg.py under Xvfb for 8 s
set -euo pipefail
dnf -y -q --setopt=install_weak_deps=False install python3-gobject gtk3 python3-cairo xorg-x11-server-Xvfb \
    dejavu-sans-fonts gobject-introspection > /dev/null
rpm -q python3 python3-gobject python3-cairo gtk3 gobject-introspection
Xvfb :5 -screen 0 1280x800x24 > /tmp/xvfb.log 2>&1 &
sleep 2
rc=0
timeout 8 env DISPLAY=:5 NO_AT_BRIDGE=1 python3 /kit/kit/qube/gtkimg.py --frames-file /tmp/frames --fps 30 > /tmp/gtk.log 2>&1 || rc=$?
echo "gtkimg exit status $rc (124 = still running when timeout stopped it)"
cat /tmp/gtk.log
echo "frames file: $(cat /tmp/frames 2>&1)"
