import hashlib
import sys

G = "<lab-run>/gui"
PATH = G + "/kit/dom0/preflight.sh"
OLD = (
    'xfconf=$(xrun xfconf-query -c xfwm4 -p /general/use_compositing 2> /dev/null || echo unknown)\n'
    'echo "XFWM4 use_compositing=$xfconf"\n'
)
NEW = (
    '# xfconf and the screen saver answer on the session bus, which runuser alone does not provide\n'
    'xdbus() {\n'
    '    local uid\n'
    '    uid=$(id -u "$XUSER")\n'
    '    xrun env XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" "$@"\n'
    '}\n'
    'for p in use_compositing unredirect_overlays; do\n'
    '    echo "XFWM4 $p=$(xdbus xfconf-query -c xfwm4 -p "/general/$p" 2> /dev/null || echo unknown)"\n'
    'done\n'
    '# process names are cut to 15 characters (xfce4-screensav), so match the full command line\n'
    "pgrep -a -u \"$XUSER\" -f 'xfce4-screensaver|xscreensaver|light-locker|xss-lock|xfce4-power-manager' |\n"
    "    sed 's/^/SCREENSAVER process /' || echo \"SCREENSAVER process none\"\n"
    'echo "SCREENSAVER query: $(xdbus xfce4-screensaver-command --query 2>&1 | tr \'\\n\' \' \')"\n'
    'sid=$(loginctl show-user "$XUSER" -p Display --value 2> /dev/null || true)\n'
    'echo "SCREENSAVER logind session=${sid:-none} $(if [ -n "$sid" ]; then loginctl show-session "$sid" -p LockedHint -p IdleHint 2> /dev/null | tr \'\\n\' \' \'; fi)"\n'
    "xrun xset q | sed -n '/^Screen Saver/,/timeout/p;/^DPMS/,$p' | sed 's/^/SCREENSAVER xset /' || echo \"SCREENSAVER xset unavailable\"\n"
)
text = open(PATH).read()
if text.count(OLD) != 1:
    sys.exit("ABORT: preflight.sh: expected 1 match, found %d" % text.count(OLD))
before = hashlib.sha256(text.encode()).hexdigest()
text = text.replace(OLD, NEW)
open(PATH, "w").write(text)
print("EDITED dom0/preflight.sh sha256 %s -> %s" % (before, hashlib.sha256(text.encode()).hexdigest()))
