#!/bin/bash
# Run the qubes-session harness against: unmodified upstream main, prototype
# 0004, the "( trap - INT QUIT; exec ... ) &" variant and the committed fix.
set -u
H=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-startup/tests/qubes-session-harness
B=/srv/qubes-lab/runs/perf-broad-20261208
IMPL=$B/impl/vm-startup
GUI=$IMPL/qubes-gui-agent-linux
OUT=/srv/qubes-lab/runs/perf-broad-20261208/verify-impl-vm-startup-fable/fix2
W=$(mktemp -d /srv/qubes-lab/runs/perf-broad-20261208/verify-impl-vm-startup-fable/harness-trees.XXXX)
trap 'rm -rf "$W"' EXIT

mk_tree() { # name rev
    mkdir -p "$W/$1/appvm-scripts/usrbin" "$W/$1/appvm-scripts/etc/xdgautostart"
    git -C "$GUI" show "$2:appvm-scripts/usrbin/qubes-session" > "$W/$1/appvm-scripts/usrbin/qubes-session"
    git -C "$GUI" show "$2:appvm-scripts/etc/xdgautostart/qubes-qrexec-fork-server.desktop" \
        > "$W/$1/appvm-scripts/etc/xdgautostart/qubes-qrexec-fork-server.desktop"
}

mk_tree upstream main
mk_tree prototype-0004 main
patch -s -d "$W/prototype-0004" -p1 < "$B/vm-lifecycle/patches/0004-gui-agent-start-qrexec-fork-server-before-autostart.patch"
mk_tree fixed "${FIX_REV:-perf/vm-startup}"
mk_tree trap-variant "${FIX_REV:-perf/vm-startup}"
python3 - "$W/trap-variant/appvm-scripts/usrbin/qubes-session" <<'EOF'
import sys
p = sys.argv[1]
s = open(p).read()
old = "    /usr/bin/qrexec-fork-server\n"
assert s.count(old) == 1
s = s.replace(old, "    ( trap - INT QUIT; exec /usr/bin/qrexec-fork-server ) &\n")
open(p, "w").write(s)
EOF

for t in upstream prototype-0004 trap-variant fixed; do
    echo "=== $t"
    GUI_AGENT_DIR=$W/$t CORE_AGENT_DIR=$IMPL/qubes-core-agent-linux \
        python3 -m pytest -v -p no:cacheprovider "$H/test_qubes_session_forkserver.py" 2>&1 | tee "$OUT/fix2-harness-full-$t.txt" |
        grep -E '(PASSED|FAILED|SKIPPED|ERROR)( |$)|[0-9]+ (passed|failed)' |
        sed -e 's/^.*:://'
done
