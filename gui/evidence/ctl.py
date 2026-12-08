PH = [
 ('idle',        0, 20),
 ('xterm-top',  25, 25),
 ('xterm-text', 55, 25),
 ('xfce-top',   85, 25),
 ('xfce-text', 115, 25),
 ('xterm-motion', 145, 25),
]
END = 175
# qube side (user): run realistic workloads on an absolute schedule
import sys, time, subprocess, os
T0 = float(sys.argv[1])
env = dict(os.environ, DISPLAY=':0')
loop = 'while :; do date; ls -l /usr/bin | head -40; sleep 0.05; done'
cmds = {
 'xterm-top':  ['xterm', '-T', 'pbgui-xterm', '-geometry', '120x40', '-e', 'top', '-d', '0.2'],
 'xterm-text': ['xterm', '-T', 'pbgui-xterm', '-geometry', '120x40', '-e', 'bash', '-c', loop],
 'xfce-top':   ['xfce4-terminal', '--disable-server', '-T', 'pbgui-xfce', '--geometry', '120x40', '-x', 'top', '-d', '0.2'],
 'xfce-text':  ['xfce4-terminal', '--disable-server', '-T', 'pbgui-xfce', '--geometry', '120x40', '-x', 'bash', '-c', loop],
 'xterm-motion': ['xterm', '-T', 'pbgui-xterm', '-geometry', '120x40'],
}
def until(t):
    d = t - time.time()
    if d > 0: time.sleep(d)
for name, st, du in PH:
    if name not in cmds: continue
    until(T0 + st - 2)
    p = subprocess.Popen(cmds[name], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until(T0 + st + du - 1)
    p.terminate()
    try: p.wait(3)
    except Exception: p.kill()
print('ctl done')
