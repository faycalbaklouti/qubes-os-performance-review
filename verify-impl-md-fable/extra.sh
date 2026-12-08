#!/bin/bash
# fable verifier: mutation and edge checks. Bounded loops only. Run under systemd-run MemoryMax.
set -u
R=/srv/qubes-lab/runs/perf-broad-20261208
V=$R/verify-impl-md-fable; S=$V/wt2
PY=$R/impl/maintenance/venv/bin/python
QREXEC=$R/impl/maintenance/deps/qubes-core-qrexec; GB=$R/impl/dom0-desktop/pydeps
M=$R/impl/maintenance; D=$R/impl/dom0-desktop
res() { grep -E '^(FAILED|PASSED|E  ) |[0-9]+ (passed|failed)|^RESULT' | cut -c1-190 | head -${1:-8}; }
fresh() { rm -rf $S; git clone -q --no-checkout "$1" $S 2>/dev/null; git -C $S checkout -q --detach "$2"; }

echo "## (a) 1e5b4b3 mutated to overwrite unconditionally: test_014 must fail"
fresh $D/qubes-core-admin-client 1e5b4b3
sed -i 's/if vm._power_state_cache is None:/if True:/' $S/qubesadmin/app.py
git -C $S diff --stat | tail -1
(cd $S && PYTHONPATH=$S/test-packages:$S timeout 300 python3 -m pytest -p no:cacheprovider -q -s -rf qubesadmin/tests/app.py -k "test_013_refresh or test_014_refresh or test_050" 2>&1 | res)

echo "## (b) be7b8c3 test without the domain-add event must fail (test depends on the dispatcher)"
fresh $D/qubes-desktop-linux-manager be7b8c3
sed -i '/widget.dispatcher.handle(None, "domain-add", vm="new-qube")/d' $S/qui/tests/test_disk_space.py
git -C $S diff --stat | tail -1
(cd $S && PYTHONPATH=$S:$D/qubes-core-admin-client:$QREXEC:$GB timeout 300 xvfb-run -a python3 -m pytest -p no:cacheprovider -q -rf qui/tests/test_disk_space.py 2>&1 | res)

echo "## (c) 4aef464: hover a row while qubesd is down (5 query-tooltip emissions)"
fresh $D/qubes-desktop-linux-manager 4aef464
cat > $S/qui/tests/test_zz_fable.py <<'PYEOF'
from qubesadmin import exc
import qui.tray.domains as domains_widget
from qui.tests.test_domains import *  # noqa

def test_hover_qubesd_down(widget_factory, capfd):
    widget = widget_factory(halted=["work"])
    vm = widget.qapp.domains["work"]
    widget.dispatcher.handle("work", "domain-pre-start")
    widget.qapp._qubes["work"].running = True
    widget.qapp.update_vm_calls()
    widget.dispatcher.handle("work", "domain-start")
    calls = []
    def down(*a, **k):
        calls.append(a)
        raise exc.QubesDaemonCommunicationError("down")
    widget.qapp.qubesd_call = down
    label = widget.menu_items[vm].name.label
    rets = [label.emit("query-tooltip", 0, 0, False, domains_widget.Gtk.Tooltip()) for _ in range(5)]
    err = capfd.readouterr().err
    print("RESULT down: emits=5 qubesd attempts=%d tracebacks=%d returns=%s markup=%r" % (
        len(calls), err.count("Traceback"), rets, label.get_tooltip_markup()))
    del widget.qapp.qubesd_call
    r = label.emit("query-tooltip", 0, 0, False, domains_widget.Gtk.Tooltip())
    print("RESULT back: return=%s markup=%r" % (r, label.get_tooltip_markup()))
PYEOF
(cd $S && PYTHONPATH=$S:$D/qubes-core-admin-client:$QREXEC:$GB timeout 300 xvfb-run -a python3 -m pytest -p no:cacheprovider -q -s qui/tests/test_zz_fable.py 2>&1 | res)

echo "## (d) vmupdate: _parse_progress fuzz (20000 bounded) and bar with non-finite values"
fresh $M/qubes-core-admin-linux cd5dd0a
(cd $S && PYTHONPATH=$S:$M/qubes-core-admin-client timeout 300 $PY - <<'PYEOF'
import math, random, io, contextlib
from vmupdate.qube_connection import QubeConnection
from vmupdate.update_manager import SimpleTerminalBar
random.seed(20261208)
words = ["nan","NaN","inf","-inf","+Infinity","1e999","-1e999","1e308","1e-400","0","-0.0","100","100.0","99.999","250","-3",
         "1_0","0x10","٣","１２","  ","", "\t","12 monkeys","a 5","5 a","1.2.3","--","%","50%","1e2","1E2",".5","5.","+7","nan(1)","infinity"]
bad = 0; fin100 = 0
def old(line):
    try: return float(line)
    except ValueError:
        try: return float(line.split()[-1])
        except ValueError: return None
        except IndexError: return "IndexError"
diff_wellformed = 0
for i in range(20000):
    k = random.randint(1,3)
    line = " ".join(random.choice(words) for _ in range(k)) if i % 2 else "%.2f" % random.uniform(0, 100)
    p = QubeConnection._parse_progress(line)
    if p is not None and not (isinstance(p, float) and math.isfinite(p) and 0.0 <= p <= 100.0): bad += 1
    if i % 2 == 0 and p != old(line): diff_wellformed += 1
print("RESULT parse: outside finite 0..100:", bad, "| differs from old code on well-formed 0.00-100.00:", diff_wellformed)
print("RESULT parse samples:", {w: QubeConnection._parse_progress(w) for w in ["nan","inf","1e999","250","-3","1_0","１２","   ","x 100","-0.0"]})
SimpleTerminalBar.reinit_class()
buf = io.StringIO()
with contextlib.redirect_stderr(buf):
    b = SimpleTerminalBar(100, 0, "vm1 (updating)")
    for v in (float("nan"), float("inf"), -float("inf"), 5.0):
        b.update(v)
    b.set_description("vm1 (success)")
print("RESULT bar non-finite: no exception; lines:", buf.getvalue().splitlines())
# float accumulation: 10000 steps of 0.01
buf = io.StringIO()
with contextlib.redirect_stderr(buf):
    b = SimpleTerminalBar(100, 0, "vm2 (updating)")
    b.update(0.0)
    for _ in range(10000): b.update(0.01)
    final = b.progress
    b.set_description("vm2 (success)")
ls = buf.getvalue().splitlines()
print("RESULT accumulate: final=%r lines=%d first=%r last3=%r" % (final, len(ls), ls[0], ls[-3:]))
PYEOF
) 2>&1 | res 8

echo "## (e) tarwriter: 150 random files (<= 2 MiB), parent function vs commit function"
fresh $M/qubes-core-admin 0aa8b8e
git -C $S show 0aa8b8e^:qubes/tarwriter.py > $V/tarwriter_parent.py
(cd $S && timeout 300 $PY - $V/tarwriter_parent.py <<'PYEOF'
import importlib.util, io, random, sys
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
new = load("tw_new", "qubes/tarwriter.py"); old = load("tw_old", sys.argv[1])
random.seed(8122026); B = new.BUF_SIZE; diff = 0; zero_bufs = 0
for i in range(150):
    size = random.choice([random.randint(0, 5*B), random.randint(1,5)*B, random.randint(1,5)*B + random.choice([1,100,511,512,513])])
    data = bytearray(size)
    for _ in range(random.randint(0, 4)):
        if not size: break
        off = random.choice([random.randrange(size), max(0, random.randint(0,5)*B - random.choice([0,1,512,513]))]) % size
        ln = random.choice([1, 511, 512, 513, B, B+1, random.randint(1, 2*B)])
        data[off:off+ln] = b"a" * len(data[off:off+ln])
    zero_bufs += any(data[o:o+B] == bytes(B) for o in range(0, size - B + 1, B))
    a = list(old.get_sparse_map(io.BytesIO(bytes(data)))); b = list(new.get_sparse_map(io.BytesIO(bytes(data))))
    diff += a != b
# short reads (pipe-like): reader returning at most 1000 bytes per call
class Short(io.BytesIO):
    def readinto(self, b): return super().readinto(memoryview(b)[:1000])
d = bytearray(3*B); d[B+7:B+9] = b"xx"
sr = list(old.get_sparse_map(Short(bytes(d)))) == list(new.get_sparse_map(Short(bytes(d))))
print("RESULT tarwriter: cases=150 with-zero-buffer=%d map-differences=%d short-read-equal=%s" % (zero_bufs, diff, sr))
PYEOF
) 2>&1 | res 4
rm -rf $S $V/tarwriter_parent.py
