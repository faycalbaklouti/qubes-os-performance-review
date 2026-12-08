# custom-persist checks (root, --no-gui)
J() { journalctl -b -o short-precise --no-pager "$@"; }
echo "== service flag: $(ls /run/qubes-service/ | grep -c custom-persist) flags: $(ls /run/qubes/ | grep disable_persistent | tr '\n' ' ')"
echo "== reload lines: $(J | grep -c 'Reload requested from client')"
systemctl status home.mount usr-local.mount --no-pager 2>&1 | grep -E "^\S+ (home|usr-local).mount|Active:|Condition:|unmet" | head -8
echo "== mounts: /home <- $(findmnt -n -o SOURCE /home)  /usr/local <- $(findmnt -n -o SOURCE /usr/local)"
echo "== state: $(systemctl is-system-running)  failed: $(systemctl --failed --no-legend --plain | wc -l)"
J -u qubes-mount-dirs.service | tail -4
