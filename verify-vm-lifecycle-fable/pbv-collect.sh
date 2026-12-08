#!/bin/bash
# runs as root inside pb-verify-1
echo "## cmdline: $(tr ' ' '\n' </proc/cmdline | grep -E '^pbv_' | tr '\n' ' ')"
echo "## services: $(ls /run/qubes-service | grep -E 'custom-persist' | tr '\n' ' ')"
echo "## is-system-running: $(systemctl is-system-running 2>&1)"
echo "## failed units: $(systemctl --failed --no-legend --plain | awk '{print $1}' | tr '\n' ' ')"
echo "## reload lines:"; journalctl -b --no-pager -o short-monotonic | grep -E "Reload requested|Reloading finished" | cut -c1-140
echo "## mounts:"; for m in /rw /home /usr/local; do echo "$m <- $(findmnt -n -o SOURCE,FSTYPE,OPTIONS --target $m | head -1 | cut -c1-90) mountpoint=$(mountpoint -q $m && echo yes || echo no)"; done
systemctl show home.mount usr-local.mount rw.mount qubes-mount-dirs.service qubes-bind-dirs.service local-fs.target -p Id -p ActiveState -p SubState -p ConditionResult -p Result 2>/dev/null | paste - - - - - | sed 's/^/   /'
echo "## flags: $(ls /run/qubes/ | grep disable_persistent | tr '\n' ' ')"
echo "## generator outputs: $(ls /run/systemd/generator /run/systemd/generator.late 2>/dev/null | tr '\n' ' ')"
echo "## unit states hash (name load active sub, excluding session/scope/device noise):"
systemctl list-units --all --no-legend --plain --no-pager | awk '{print $1,$2,$3,$4}' | grep -v -E '\.scope|\.device|^run-|user@|user-runtime|session-|sys-devices|dev-|systemd-fsck@' | sort > /run/pbv-units.txt; wc -l < /run/pbv-units.txt; md5sum < /run/pbv-units.txt
echo "## fork server:"
for p in $(pgrep -x qrexec-fork-ser); do echo "   pid=$p ppid=$(awk '{print $4}' /proc/$p/stat) pcomm=$(cat /proc/$(awk '{print $4}' /proc/$p/stat)/comm) $(grep SigIgn /proc/$p/status | tr '\t' ' ') cg=$(cat /proc/$p/cgroup) ctx=$(cat /proc/$p/attr/current | tr -d '\0') nenv=$(tr '\0' '\n' </proc/$p/environ | wc -l) envnames_md5=$(tr '\0' '\n' </proc/$p/environ | cut -d= -f1 | grep -v '^_$' | sort | md5sum | cut -c1-8) gio=$(tr '\0' '\n' </proc/$p/environ | grep -c '^GIO_LAUNCHED') dbus=$(tr '\0' '\n' </proc/$p/environ | grep '^DBUS_SESSION_BUS_ADDRESS=') xdgrt=$(tr '\0' '\n' </proc/$p/environ | grep '^XDG_RUNTIME_DIR=') sess=$(tr '\0' '\n' </proc/$p/environ | grep '^XDG_SESSION_ID=') fds=$(ls /proc/$p/fd | wc -l)"; done
tr '\0' '\n' < /proc/$(pgrep -x qrexec-fork-ser | head -1)/environ 2>/dev/null | cut -d= -f1 | sort > /run/pbv-forkenv.txt
echo "   listeners on socket: $(ss -xlnp 2>/dev/null | grep -c 'qrexec-server.user.sock')  socket ctime: $(stat -c %z /var/run/qubes/qrexec-server.user.sock 2>/dev/null)"
echo "   qubes-session: $(for p in $(pgrep -f 'bash.*qubes-session$'); do echo "pid=$p $(grep SigIgn /proc/$p/status | tr '\t' ' ')"; done)"
echo "## session timeline (guest wall clock):"
journalctl -b --no-pager -o short-precise | grep -E "Reached target qubes-graphical-session|Started qubes-qrexec-agent|Startup finished" | cut -c1-140 | sed 's/^/   /'
