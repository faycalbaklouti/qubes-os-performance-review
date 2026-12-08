# unit name, active, sub for persistent unit types (no scopes/sessions/devices)
systemctl list-units --all --no-legend --plain --type=service,target,socket,timer,mount,path,swap,automount |
    awk '{print $1, $3, $4}' |
    grep -vE '^(run-user-|user@|user-runtime-dir@|session-|systemd-fsck@|dev-)' | sort
