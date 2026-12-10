#!/bin/bash
# usage: loaded-driver.sh XORG-PID [EXPECTED-FILE]
# Hashes the dummyqbs_drv.so file the running Xorg has mapped (through /proc/PID/map_files, so a bind
# mount or a replaced file cannot hide what is really loaded) and compares it with EXPECTED-FILE.
# map_files needs a capability of the initial user namespace (root in a qube has it, root in a rootless
# container does not); without it the mapped path is hashed instead and the line says via=path.
set -euo pipefail
. /tmp/perf2bm/qube/common.sh
XP=$1
EXPECTED=${2:-}
line=$(grep -m1 'dummyqbs_drv\.so' "/proc/$XP/maps") || { echo "DRIVER xorg_pid=$XP loaded=none"; exit 1; }
range=${line%% *}
path=/${line#*/}
if loaded=$(sha256sum 2> /dev/null < "/proc/$XP/map_files/$range"); then
    via=map_files
else
    loaded=$(sha256sum < "$path")
    via=path
fi
loaded=${loaded%% *}
expected=-
match=unchecked
if [ -n "$EXPECTED" ]; then
    expected=$(sha256sum < "$EXPECTED" | cut -d' ' -f1)
    if [ "$loaded" = "$expected" ]; then match=yes; else match=no; fi
fi
bind=no
if mountpoint -q "$DRV"; then bind=yes; fi
echo "DRIVER xorg_pid=$XP xorg_start=$(stat -c %Y "/proc/$XP") mapped_path=$path loaded_sha256=$loaded expected_sha256=$expected match=$match via=$via bind_mounted=$bind"
[ "$match" != no ]
