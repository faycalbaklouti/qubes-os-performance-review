#!/bin/bash
# Runs as root inside the throwaway qube pb-verify-1. Modes: marks | patch | collect
set -eu
mode=$1
python3 - "$mode" <<'PY'
import sys
mode = sys.argv[1]
S = '/usr/bin/qubes-session'
W = '/etc/qubes-rpc/qubes.WaitForSession'
D = '/etc/xdg/autostart/qubes-qrexec-fork-server.desktop'
M = '/tmp/pb-marks'
tgt = '    systemctl --user start qubes-graphical-session.target\nfi\n'
tgt_mark = 'echo "session-target-started $EPOCHREALTIME" >> %s\n' % M
if mode == 'marks':
    s = open(S).read()
    assert 'pb-marks' not in s and s.count(tgt) == 1
    s = s.replace(tgt, tgt + tgt_mark)
    a = '/usr/bin/qubes-session-autostart QUBES X-QUBES "X-$VMTYPE" "X-$UPDTYPE"\n'
    assert s.count(a) == 1
    s = s.replace(a, 'echo "autostart-begin $EPOCHREALTIME" >> %s\n' % M + a +
                  'echo "autostart-end $EPOCHREALTIME" >> %s\n' % M)
    open(S, 'w').write(s)
    w = open(W).read()
    assert 'pb-marks' not in w
    loop = '        sleep 0.1\n    done\nfi\n'
    assert w.count(loop) == 1, w
    w = w.replace(loop, loop + 'echo "wfs-socket-ok $(date +%%s.%%N)" >> %s\n' % M)
    end = '\nexit 0\n'
    assert w.count(end) == 1
    w = w.replace(end, '\necho "wfs-exit $(date +%%s.%%N)" >> %s\n'
                  '[ -e /tmp/pb-ps-at-wfs-exit ] || ps -eo pid,etimes,args > /tmp/pb-ps-at-wfs-exit || true\n' % M + end)
    open(W, 'w').write(w)
    print('marks applied')
elif mode == 'patch':
    s = open(S).read()
    assert s.count(tgt + tgt_mark) == 1 and 'qrexec-fork-server' not in s
    s = s.replace(tgt + tgt_mark, tgt + tgt_mark +
                  '\nif [ -x /usr/bin/qrexec-fork-server ]; then\n'
                  '    /usr/bin/qrexec-fork-server\nfi\n'
                  'echo "forkserver-returned $EPOCHREALTIME" >> %s\n' % M)
    open(S, 'w').write(s)
    d = open(D).read()
    assert 'NotShowIn' not in d and d.endswith('Type=Application\n'), d
    open(D, 'w').write(d + 'NotShowIn=X-QUBES;\n')
    print('fix 2 applied')
PY
if [ "$mode" = collect ]; then
    J() { journalctl -b -o short-unix --no-pager "$@"; }
    echo "versions: $(rpm -q qubes-gui-agent qubes-core-qrexec-vm qubes-core-agent | tr '\n' ' ')"
    echo "session has fork server line: $(grep -c '^    /usr/bin/qrexec-fork-server' /usr/bin/qubes-session)  desktop NotShowIn: $(grep -c NotShowIn /etc/xdg/autostart/qubes-qrexec-fork-server.desktop)"
    echo "state: $(systemctl is-system-running) reloads: $(J | grep -c 'Reload requested from client')"
    J | grep -E "Reached target qubes-graphical-session.target" | head -1 | cut -c1-110
    J | grep -E "Startup finished" | head -3 | cut -c1-110
    echo "socket ctime: $(stat -c %Z.%z /var/run/qubes/qrexec-server.user.sock | cut -c1-60)"
    echo "-- marks:"; cat /tmp/pb-marks
    echo "-- processes of interest when the first WaitForSession exited:"
    grep -E "qubes-session-autostart|qubes-keymap|icon-sender|polkit|keyring|qrexec-fork-server$|xfsettingsd|pipewire|pulseaudio" /tmp/pb-ps-at-wfs-exit | cut -c1-110
    echo "-- now:"
    for p in $(pgrep -f -x /usr/bin/qrexec-fork-server); do echo "fork server pid $p ppid $(awk '/^PPid/{print $2}' /proc/$p/status) $(grep SigIgn /proc/$p/status | tr -s '\t' ' ')"; done
    ps -eo pid,etimes,args | grep -E "qubes-session-autostart|qubes-keymap|icon-sender|polkit|keyring" | grep -v grep | cut -c1-110
fi
