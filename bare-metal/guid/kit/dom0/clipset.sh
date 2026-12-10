#!/bin/bash
# usage: clipset.sh FILE SIZE < TEXT      run as the desktop user under flock /run/qubes/appviewer.lock (func.sh)
# Puts TEXT into dom0's global clipboard the way the clipboard widget's "Copy dom0 clipboard" does
# (qui/clipboard.py, qubes-desktop-linux-manager 4.3.26): data, source dom0, X event time 0, metadata.
set -euo pipefail
umask 0002
cat > "$1"
printf dom0 > "$1.source"
printf 0 > "$1.xevent"
printf '{\n"vmname":"dom0",\n"xevent_timestamp":0,\n"successful":1,\n"copy_action":1,\n"paste_action":0,\n"malformed_request":0,\n"cleared":0,\n"qrexec_clipboard":0,\n"sent_size":%s,\n"buffer_size":256000,\n"protocol_version_xside":65544,\n"protocol_version_vmside":65544,\n}\n' "$2" > "$1.metadata"
