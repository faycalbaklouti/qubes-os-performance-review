#!/bin/bash
# usage: preflight.sh QUBE TEMPLATE      (read-only)
set -euo pipefail
. "$(dirname "$0")/lib.sh"
QUBE=$1
TEMPLATE=$2
echo "HOST $(hostname) date=$(date -u +%FT%TZ) uptime=$(uptime | sed 's/^ *//')"
echo "RELEASE $(cat /etc/qubes-release 2> /dev/null || echo unknown)"
for p in qubes-release qubes-core-dom0 qubes-core-admin-client qubes-gui-daemon qubes-gui-dom0 \
    qubes-desktop-linux-manager xen xen-hypervisor xen-libs kernel kernel-latest xorg-x11-server-Xorg \
    xfwm4 lightdm python3-xlib xdotool; do
    { rpm -q "$p" 2>&1 || true; } | sed 's/^/PKG /'
done
grep -H -E '^\[|^enabled' /etc/yum.repos.d/qubes-dom0.repo 2> /dev/null | paste - - | sed 's/^/REPO /' || true
xl info | grep -E '^(host|release|xen_version|xen_extra|nr_cpus|nr_nodes|cores_per_socket|threads_per_core|cpu_mhz|hw_caps|virt_caps|total_memory|free_memory|xen_commandline)' | sed 's/^/XEN /'
xenpm get-cpufreq-para 0 2> /dev/null | grep -E 'driver|governor|current_frequency|turbo' | sed 's/^/CPUFREQ /' || echo "CPUFREQ unavailable"
grep -m1 'model name' /proc/cpuinfo | sed 's/^/CPU /'
pgrep -a -x Xorg | sed 's/^/DOM0X /' || echo "DOM0X no Xorg running"
grep -E 'LoadModule: "(ast|modesetting|fbdev|vesa|amdgpu|radeon|nouveau|intel)"|\((II|WW|EE)\) (AST|modeset|modesetting|FBDEV|VESA)\(0\): (Output|Modeline .*preferred|Using|.*glamor|.*[Aa]cceleration)' \
    /var/log/Xorg.0.log 2> /dev/null | head -20 | sed 's/^/DOM0X /' || true
grep -h -E '^autologin-(user|session)' /etc/lightdm/lightdm.conf /etc/lightdm/lightdm.conf.d/*.conf 2> /dev/null | sed 's/^/LIGHTDM /' || true
x_session
echo "SESSION display=$XDISPLAY xauthority=$XAUTH qvm-start-daemon=$(pgrep -u "$XUSER" -f qvm-start-daemon | head -1 || echo NOT-RUNNING)"
xrun xrandr --current 2> /dev/null | head -4 | sed 's/^/XRANDR /' || echo "XRANDR unavailable"
for t in xwd xfce4-screenshooter import xdotool xprop xwininfo xrandr; do
    echo "TOOL $t=$(command -v "$t" || echo missing)"
done
echo "TOOL python3-xlib=$(has_xlib && echo present || echo missing)"
# xfconf and the screen saver answer on the session bus, which runuser alone does not provide
xdbus() {
    local uid
    uid=$(id -u "$XUSER")
    xrun env XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" "$@"
}
for p in use_compositing unredirect_overlays; do
    echo "XFWM4 $p=$(xdbus xfconf-query -c xfwm4 -p "/general/$p" 2> /dev/null || echo unknown)"
done
# process names are cut to 15 characters (xfce4-screensav), so match the full command line
pgrep -a -u "$XUSER" -f 'xfce4-screensaver|xscreensaver|light-locker|xss-lock|xfce4-power-manager' |
    sed 's/^/SCREENSAVER process /' || echo "SCREENSAVER process none"
echo "SCREENSAVER query: $(xdbus xfce4-screensaver-command --query 2>&1 | tr '\n' ' ')"
sid=$(loginctl show-user "$XUSER" -p Display --value 2> /dev/null || true)
echo "SCREENSAVER logind session=${sid:-none} $(if [ -n "$sid" ]; then loginctl show-session "$sid" -p LockedHint -p IdleHint 2> /dev/null | tr '\n' ' '; fi)"
xrun xset q | sed -n '/^Screen Saver/,/timeout/p;/^DPMS/,$p' | sed 's/^/SCREENSAVER xset /' || echo "SCREENSAVER xset unavailable"
if qvm-check -q "$TEMPLATE" 2> /dev/null; then
    echo "TEMPLATE $TEMPLATE exists; $(for p in virt_mode kernel memory maxmem vcpus; do printf '%s=%s ' "$p" "$(qvm-prefs "$TEMPLATE" "$p")"; done)"
else
    echo "TEMPLATE $TEMPLATE MISSING"
fi
if qvm-check -q "$QUBE" 2> /dev/null; then
    echo "QUBE $QUBE exists throwaway=$(is_throwaway "$QUBE" && echo yes || echo NO-will-refuse)"
else
    echo "QUBE $QUBE does not exist yet (create makes it)"
fi
xl list | sed 's/^/XL /'
