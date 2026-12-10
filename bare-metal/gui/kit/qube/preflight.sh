#!/bin/bash
# usage: preflight.sh [EXPECTED-VERSION-RELEASE]
# Read-only facts about the throwaway qube: package versions, enabled Qubes repositories, the
# loaded driver, and which workloads can run.
set -euo pipefail
. /tmp/perf2bm/qube/common.sh
EXPECTED=${1:-}
echo "QUBE kernel=$(uname -r) os=$(. /etc/os-release && echo "$PRETTY_NAME")"
for p in qubes-gui-agent xorg-x11-server-Xorg xen-libs gtk3 python3-gobject python3-cairo xfce4-terminal firefox mesa-dri-drivers; do
    echo "PKG $(rpm -q "$p" 2>&1 | tail -1)"
done
grep -H -E '^\[|^enabled' /etc/yum.repos.d/qubes-r4*.repo 2> /dev/null | paste - - | sed 's/^/REPO /' || true
INSTALLED=$(rpm -q --qf '%{VERSION}-%{RELEASE}' qubes-gui-agent)
echo "GUIAGENT installed=$INSTALLED kit_drivers=${EXPECTED:-?} match=$([ "$INSTALLED" = "$EXPECTED" ] && echo yes || echo no)"
echo "GUIDOMID $(grep -o 'GUIDomID" *"[0-9]*"' /etc/X11/xorg-qubes.conf 2> /dev/null || echo unknown)"
if XP=$(xorg_pid :0); then "$Q/loaded-driver.sh" "$XP" "$DRV" || true; else echo "DRIVER xorg :0 not running"; fi
if [ -d "$D/drivers" ]; then (cd "$D/drivers" && sha256sum -c SHA256SUMS | sed 's/^/KITDRIVER /'); fi
if gtk_err=$(as_user :0 python3 -c 'import gi, cairo; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk' 2>&1); then
    gtk=yes
else
    gtk=no
    echo "GTK3-PYTHON missing: $(tail -1 <<< "$gtk_err") (gtkimg and the tray icon need python3-gobject, python3-cairo and gobject-introspection in the template)"
fi
echo "CAN term=$(command -v xfce4-terminal > /dev/null && echo yes || echo no) gtkimg=$gtk tray=$gtk browser=$(command -v firefox > /dev/null && echo yes || echo no) glxgears=$(command -v glxgears > /dev/null && echo yes || echo no)"
echo "MEM $(grep -E 'MemTotal|MemAvailable' /proc/meminfo | tr -s ' ' | paste -sd' ') vcpus=$(nproc)"
[ -z "$EXPECTED" ] || [ "$INSTALLED" = "$EXPECTED" ]
