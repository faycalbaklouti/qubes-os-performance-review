#!/bin/bash
set -u
R=/srv/qubes-lab/runs/perf-broad-20261208; V=$R/verify-impl-md-fable; S=$V/wt2
QREXEC=$R/impl/maintenance/deps/qubes-core-qrexec; GB=$R/impl/dom0-desktop/pydeps; D=$R/impl/dom0-desktop
rm -rf $S; git clone -q --no-checkout $D/qubes-desktop-linux-manager $S 2>/dev/null; git -C $S checkout -q --detach 4aef464
cat > $S/qui/tests/test_zz_fable.py <<'PYEOF'
import os
from qubesadmin import exc
import qui.tray.domains as domains_widget
from qui.tests.test_domains import widget_factory  # noqa

def test_hover_qubesd_down(widget_factory, capfd):
    out = open(os.environ["FABLE_OUT"], "w")
    widget = widget_factory(halted=["work"])
    vm = widget.qapp.domains["work"]
    widget.dispatcher.handle("work", "domain-pre-start")
    widget.qapp._qubes["work"].running = True
    widget.qapp.update_vm_calls()
    widget.dispatcher.handle("work", "domain-start")
    calls = []
    orig = widget.qapp.qubesd_call
    def down(*a, **k):
        calls.append(a)
        raise exc.QubesDaemonCommunicationError("down")
    widget.qapp.qubesd_call = down
    label = widget.menu_items[vm].name.label
    rets = [label.emit("query-tooltip", 0, 0, False, domains_widget.Gtk.Tooltip()) for _ in range(5)]
    err = capfd.readouterr().err
    out.write("RESULT down: emits=5 qubesd attempts=%d tracebacks=%d returns=%s markup=%r cur_storage=%r\n" % (
        len(calls), err.count("Traceback"), rets, label.get_tooltip_markup(), widget.menu_items[vm].name.cur_storage))
    widget.qapp.qubesd_call = orig
    r = label.emit("query-tooltip", 0, 0, False, domains_widget.Gtk.Tooltip())
    out.write("RESULT back: return=%s markup=%r\n" % (r, label.get_tooltip_markup()))
    out.close()
PYEOF
grep -n "^def \|^@pytest.fixture" $S/qui/tests/test_domains.py | head -6
(cd $S && FABLE_OUT=$V/extra-c.out PYTHONPATH=$S:$D/qubes-core-admin-client:$QREXEC:$GB timeout 300 xvfb-run -a python3 -m pytest -p no:cacheprovider -q qui/tests/test_zz_fable.py 2>&1 | tail -3 | cut -c1-200)
cat $V/extra-c.out; rm -rf $S
