#!/usr/bin/python3
"""Dry run of the kit's X tools under Xvfb (no window manager): xq.py against fakeguid.py, evwin.py and clip.py."""
import hashlib
import json
import os
import random
import string
import subprocess
import sys
import time

K = '/g/kit'
QUBE = 'perf2bm-guid-1'
env = dict(os.environ, DISPLAY=':99', NO_AT_BRIDGE='1')


def dry(ok, name, detail):
    print('DRY %s %s: %s' % ('PASS' if ok else 'FAIL', name, detail), flush=True)


def run(*args, timeout=120):
    p = subprocess.run(args, env=env, capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout + p.stderr).strip()


def xq(*args):
    return run(sys.executable, K + '/dom0/xq.py', *args)


def state(path):
    with open(path) as f:
        return json.load(f)


def wait_file(path, seconds=20):
    end = time.monotonic() + seconds
    while not os.path.exists(path):
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def settle(path, key, want, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if state(path).get(key) == want:
                return True
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    return False


xvfb = subprocess.Popen(['Xvfb', ':99', '-screen', '0', '1024x768x24', '-nolisten', 'tcp'],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
wait_file('/tmp/.X11-unix/X99')
time.sleep(1)

fg_state = '/tmp/fakeguid.json'
fg = subprocess.Popen([sys.executable, '/g/dryrun/fakeguid.py', QUBE, 'perf2bm-guid-dry', fg_state], env=env)
wait_file(fg_state)
T = 'perf2bm-guid-dry'
rc, out = xq('wait', QUBE, T, 'present', '10')
dry(rc == 0 and out.startswith('WIN '), 'xq wait present', out)
rc, out = xq('find', QUBE, T)
dry(rc == 0 and ' x=50 y=60 w=480 h=320 ' in out, 'xq find (position and size)', out)
rc, out = xq('list', QUBE)
dry(rc == 0 and out.count('WIN ') == 2 and 'xembed=1' in out, 'xq list (window and tray icon)', out.replace('\n', ' | '))
rc, out = xq('colours', QUBE, T)
dry(rc == 0 and 'top=cc8800' in out, 'xq colours', out)
rc, out = xq('tray', QUBE)
dry(rc == 0 and out.startswith('TRAY ') and 'top=808080' in out, 'xq tray', out)
rc, out = xq('rootcolours')
dry(rc == 0 and int(out.split('distinct=')[1].split()[0]) >= 2 and 'cc8800' in out,
    'xq rootcolours (black root and the orange window on the 32-pixel grid)', out)
rc, out = xq('motion', QUBE, T, '500', '0')
dry(rc == 0 and settle(fg_state, 'motion', 500), 'xq motion 500 as fast as possible -> 500 MotionNotify',
    '%s; fake window counted %d' % (out, state(fg_state)['motion']))
rc, out = xq('motion', QUBE, T, '300', '200')
rate = float(out.split('rate_done=')[1].split()[0]) if 'rate_done=' in out else 0
dry(rc == 0 and settle(fg_state, 'motion', 800) and 180 < rate < 205, 'xq motion 300 at 200/s',
    '%s; counted %d' % (out, state(fg_state)['motion']))
rc, out = xq('keys', QUBE, T, '50', '0', 'a')
dry(rc == 0 and settle(fg_state, 'keys', 50), 'xq keys 50 (focus follows the pointer without a WM)',
    '%s; counted %d' % (out, state(fg_state)['keys']))
rc, out = xq('chord', 'Control_L+Shift_L+v')
dry(rc == 0 and settle(fg_state, 'keys', 53), 'xq chord Control_L+Shift_L+v (3 key presses)',
    '%s; counted %d' % (out, state(fg_state)['keys']))
rc, out = xq('configure', QUBE, T, '-', '-', '300', '200')
dry(rc == 0 and settle(fg_state, 'conf', [50, 60, 300, 200]), 'xq configure size',
    '%s; window conf %s' % (out, state(fg_state)['conf']))
rc, out = xq('configure', QUBE, T, '100', '100', '-', '-')
dry(rc == 0 and settle(fg_state, 'conf', [100, 100, 300, 200]), 'xq configure position',
    '%s; window conf %s' % (out, state(fg_state)['conf']))
rc, out = xq('activate', QUBE, T)
print('DRY INFO xq activate without a window manager (expected NOFOCUS here; on dom0 xfwm4 handles it): rc=%d %s' % (rc, out))
rc, out = xq('close', QUBE, T)
dry(rc == 0 and settle(fg_state, 'delete', 1), 'xq close -> WM_DELETE_WINDOW', out)
rc, out = xq('park')
dry(rc == 0 and out == 'PARKED 1023,767', 'xq park', out)
fg.kill()
rc, out = xq('wait', QUBE, T, 'absent', '10')
dry(rc == 0 and out.startswith('GONE'), 'xq wait absent', out)

ev_dir = '/tmp/ev'
ev = subprocess.Popen([sys.executable, K + '/qube/evwin.py', 'perf2bm-guid-ev', ev_dir, '--size', '400x300'], env=env,
                      stdout=subprocess.DEVNULL, stderr=open('/tmp/evwin.log', 'w'))
ok = wait_file(ev_dir + '/state.json')
dry(ok, 'evwin starts and writes state.json', open('/tmp/evwin.log').read().strip()[:200] or 'no stderr')
tag = subprocess.run([sys.executable, '-c', '''
import sys
from Xlib import X, Xatom, display
d = display.Display()
def walk(w):
    for c in w.query_tree().children:
        n = c.get_wm_name()
        if n and 'perf2bm-guid-ev' in str(n):
            return c
        f = walk(c)
        if f:
            return f
w = walk(d.screen().root)
w.change_property(d.intern_atom('_QUBES_VMNAME'), Xatom.STRING, 8, sys.argv[1].encode())
w.set_input_focus(X.RevertToParent, X.CurrentTime)
d.sync()
print('0x%x' % w.id)
''', QUBE], env=env, capture_output=True, text=True)
print('DRY INFO evwin window %s tagged with _QUBES_VMNAME for xq.py (stderr: %s)' % (tag.stdout.strip(), tag.stderr.strip()[:200]))
ES = ev_dir + '/state.json'
rc, out = xq('motion', QUBE, 'perf2bm-guid-ev', '1000', '0')
ok = settle(ES, 'motion', 1000)
lines = sum(1 for _ in open(ev_dir + '/motion.log'))
dry(rc == 0 and ok and lines == 1000, 'evwin counts 1000 XTest motions (GDK compression off) and logs each',
    '%s; state motion=%d, motion.log lines=%d' % (out, state(ES)['motion'], lines))
rc, out = xq('keys', QUBE, 'perf2bm-guid-ev', '20', '0', 'a')
dry(rc == 0 and settle(ES, 'keys', 20), 'evwin counts key presses', '%s; keys=%d' % (out, state(ES)['keys']))
with open(ev_dir + '/cmd', 'w') as f:
    f.write('resize 320 240\n')
end = time.monotonic() + 10
while time.monotonic() < end and (state(ES)['conf'] or [0, 0, 0, 0])[2:] != [320, 240]:
    time.sleep(0.1)
dry((state(ES)['conf'] or [0] * 4)[2:] == [320, 240], 'evwin command resize 320 240', 'conf=%s' % state(ES)['conf'])
with open(ev_dir + '/cmd', 'w') as f:
    f.write('move 200 150\n')
end = time.monotonic() + 10
while time.monotonic() < end and (state(ES)['conf'] or [0, 0])[:2] != [200, 150]:
    time.sleep(0.1)
dry((state(ES)['conf'] or [0] * 4)[:2] == [200, 150], 'evwin command move 200 150', 'conf=%s' % state(ES)['conf'])
rc, out = xq('close', QUBE, 'perf2bm-guid-ev')
try:
    ev.wait(10)
    exited = True
except subprocess.TimeoutExpired:
    exited = False
dry(rc == 0 and state(ES)['delete'] == 1 and exited, 'evwin: WM_DELETE_WINDOW -> delete-event, exits',
    '%s; delete=%d exited=%s' % (out, state(ES)['delete'], exited))

for size in (19, 60000):
    text = ''.join(random.Random(size).choice(string.ascii_letters + string.digits + '\n') for _ in range(size))
    with open('/tmp/clip-in.txt', 'w') as f:
        f.write(text)
    owner = subprocess.Popen([sys.executable, K + '/qube/clip.py', 'set', '/tmp/clip-in.txt', '30'], env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    first = owner.stdout.readline().strip()
    rc, out = run(sys.executable, K + '/qube/clip.py', 'get', '/tmp/clip-out.txt', '10')
    got = open('/tmp/clip-out.txt').read() if os.path.exists('/tmp/clip-out.txt') else ''
    dry(rc == 0 and hashlib.sha256(got.encode()).digest() == hashlib.sha256(text.encode()).digest(),
        'clip.py set + get, %d bytes' % size, '%s; %s' % (first, out))
    owner.kill()
    os.remove('/tmp/clip-out.txt') if os.path.exists('/tmp/clip-out.txt') else None
xvfb.kill()
