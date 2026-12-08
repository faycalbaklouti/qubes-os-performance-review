# MODEL test (no qubesd calls): is "list feature names once, Get only existing ones" byte-identical to
# the installed retrieve_gui_daemon_options()? Uses the installed qvm_start_daemon functions with fake
# feature stores. Variant B = my implementation of the report's proposal; variant C = a plausible
# wrong shortcut (truthiness) to show the test can detect a difference.
import random, sys, types
import qubesadmin.tools.qvm_start_daemon as m
from Xlib import X
m.subprocess = types.SimpleNamespace(run=lambda *a, **k: None)      # no notify-send
m.log.disabled = True
class FakeDisplay:                                                   # no X server needed
    def keysym_to_keycode(self, k): return X.NoSymbol if k == 0 else 42
    def close(self): pass
    def screen(self):
        cm = types.SimpleNamespace(alloc_named_color=lambda c: object() if c in ('red', 'white') else None)
        return types.SimpleNamespace(default_colormap=cm)
m.Display = FakeDisplay
class Feat:
    def __init__(self, d): self.d = d; self.gets = 0; self.lists = 0
    def get(self, k, default=None):
        self.gets += 1; return self.d.get(k, default)
    def keys(self):
        self.lists += 1; return iter(list(self.d))
class VM:
    def __init__(self, d): self.features = Feat(d); self.name = 'x'
def variant(vm, guivm, wrong=False):
    vnames = set(vm.features.keys()); gnames = set(guivm.features.keys())
    class Proxy:
        def __init__(s, f, names): s.f, s.names = f, names
        def get(s, k, default=None):
            if k not in s.names: return default
            v = s.f.get(k, default)
            return (v or default) if wrong else v
    a = types.SimpleNamespace(features=Proxy(vm.features, vnames), name=vm.name)
    b = types.SimpleNamespace(features=Proxy(guivm.features, gnames), name='dom0')
    return m.retrieve_gui_daemon_options(a, b)
def run(fn, dv, dg):
    vm, g = VM(dict(dv)), VM(dict(dg))
    try: out = m.serialize_gui_daemon_options(fn(vm, g))
    except Exception as e: out = 'EXC %s %s' % (type(e).__name__, e)
    return out, vm.features.gets + g.features.gets, vm.features.lists + g.features.lists
pool = {'bool': ['', '1', '0', 'yes'], 'int': ['', '0', '1', '500', '256', '999999999', '-3', 'abc', '5.5'],
        'str': ['', 'allow', 'disabled', 'Ctrl-Shift-c', 'Ctrl-Mod4-v', 'none', 'Hyper-x', 'tint', 'tint+border1',
                'bg', 'red', '0xff0000', 'nosuchcolor', 'a"b\\c']}
random.seed(20261208); N = 20000; diffB = diffC = 0; getsA = getsB = listsB = 0; nonempty = exc = 0
keys_seen = set()
for i in range(N):
    dv, dg = {}, {}
    p = random.choice([0.0, 0.1, 0.3, 0.7])
    for name, kind, _ in m.GUI_DAEMON_OPTIONS:
        f = name.replace('_', '-')
        if random.random() < p: dv['gui-' + f] = random.choice(pool[kind])
        if random.random() < p: dg['gui-default-' + f] = random.choice(pool[kind])
    if random.random() < 0.5: dv['unrelated'] = '1'; dg['gui-default-nonexistent'] = '1'; dv['gui-default-allow-fullscreen'] = ''
    a = run(m.retrieve_gui_daemon_options, dv, dg); b = run(variant, dv, dg)
    c = run(lambda x, y: variant(x, y, wrong=True), dv, dg)
    diffB += a[0] != b[0]; diffC += a[0] != c[0]; getsA += a[1]; getsB += b[1]; listsB += b[2]
    exc += a[0].startswith('EXC'); nonempty += ' = ' in a[0]
    for line in a[0].splitlines():
        if ' = ' in line: keys_seen.add(line.split('=')[0].strip())
print('options in installed code:', len(m.GUI_DAEMON_OPTIONS))
print('cases=%d (with >=1 emitted option: %d, raising identically: %d)' % (N, nonempty, exc))
print('mismatches list-first (B) vs installed (A): %d' % diffB)
print('mismatches truthiness shortcut (C) vs installed (A): %d' % diffC)
print('option keys emitted at least once:', sorted(keys_seen))
dv0 = {}; dg0 = {}
print('no gui-* features set: A gets=%d ; B gets=%d lists=%d' % (run(m.retrieve_gui_daemon_options, dv0, dg0)[1], *run(variant, dv0, dg0)[1:]))
