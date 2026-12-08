#!/usr/bin/env python3
"""qui-domains storage tooltip: startup calls and displayed tooltips (harness,
not committed). Runs the tree first on PYTHONPATH against the qubesadmin mock
app. Usage: b1_compare.py N_HALTED OUT_JSON
"""
import collections
import json
import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

import qui.tray.domains as dw  # noqa: E402
from qubesadmin.tests.mock_app import MockDispatcher, MockQube, MockQubes  # noqa: E402

n_halted, out = int(sys.argv[1]), sys.argv[2]
dw.DomainTray.register = lambda self: True
dw.DomainTray.send_notification = lambda *a: None
dw.DomainTray.withdraw_notification = lambda *a: None
dw.GLib.timeout_add_seconds = lambda *a: 0
dw.qui.decorators.DomainDecorator.icon = lambda self: Gtk.Image()

qapp = MockQubes()
specs = {}
for i in range(n_halted):
    # mix of usages, including 0 bytes (never started)
    specs[f"halted-{i:02d}"] = dict(usage=[0.0, 0.25, 0.5][i % 3])
specs["run-app"] = dict(running=True, usage=0.4)
specs["standalone"] = dict(klass="StandaloneVM", usage=0.1)
specs["tmpl"] = dict(klass="TemplateVM", usage=0.3)
specs["denied"] = dict(usage=0.2)
for name, kw in specs.items():
    qapp._qubes[name] = MockQube(name=name, qapp=qapp, **kw)
for mock_vm in qapp._qubes.values():
    mock_vm.features["expert-mode"] = None
    mock_vm.features.setdefault("gui", None)
qapp.update_vm_calls()
# storage of one qube cannot be read (policy denies admin.vm.volume.Info)
for vol in ["root", "private", "volatile", "kernel"]:
    qapp.expected_calls[("denied", "admin.vm.volume.Info", vol, None)] = (
        b"2\x00QubesDaemonAccessError\x00\x00denied\x00")

dispatcher = MockDispatcher(qapp)
widget = dw.DomainTray("org.qubes.ui.tray.Domains.harness", qapp, dispatcher,
                       MockDispatcher(qapp, api_method="admin.vm.Stats"))
widget.initialize_menu()
startup = collections.Counter(c[1] for c in qapp.actual_calls)
storage_startup = sum(v for k, v in startup.items() if k.startswith("admin.vm.volume."))
print(f"startup: {len(qapp.actual_calls)} calls, {storage_startup} storage calls;",
      dict(sorted((k, v) for k, v in startup.items() if k.startswith("admin.vm.volume."))))

# every halted qube starts; then the user points at every row
for name, kw in specs.items():
    if kw.get("running"):
        continue
    dispatcher.handle(name, "domain-pre-start")
    qapp._qubes[name].running = True
    qapp.update_vm_calls()
    for vol in ["root", "private", "volatile", "kernel"]:
        qapp.expected_calls[("denied", "admin.vm.volume.Info", vol, None)] = (
            b"2\x00QubesDaemonAccessError\x00\x00denied\x00")
    dispatcher.handle(name, "domain-start")
qapp.actual_calls.clear()
shown = {}
for vm, item in sorted(widget.menu_items.items(), key=lambda kv: str(kv[0])):
    label = item.name.label
    for _ in range(3):
        label.emit("query-tooltip", 0, 0, False, Gtk.Tooltip())
    shown[str(vm)] = label.get_tooltip_markup()
hover = collections.Counter(c[1] for c in qapp.actual_calls)
print(f"hover (3 queries per row, {len(shown)} rows): {len(qapp.actual_calls)} calls", dict(hover))
json.dump(shown, open(out, "w"), indent=1, sort_keys=True)
print("tooltips written:", out)
