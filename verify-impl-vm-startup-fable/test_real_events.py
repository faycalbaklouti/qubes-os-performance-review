"""Verifier test: drive the appmenus extension through REAL qubes-core-admin
DispVM code (mocked storage/libvirt, as core-admin unit tests do) and record
which update/remove calls the extension makes.  EXT_DIR selects the revision."""
import os, sys
sys.path.insert(0, "/srv/qubes-lab/runs/perf-broad-20261208/src/qubes-core-admin")
sys.path.insert(0, os.environ["EXT_DIR"])
from unittest import mock
import qubes.vm.dispvm
import qubes.tests.vm.dispvm as base
import qubesappmenusext

EXPECT = os.environ.get("EXPECT", "post")


class TC_Real(base.TC_00_DispVM):
    def setUp(self):
        super().setUp()
        self.ext = qubesappmenusext.AppmenusExtension()
        self.calls = []

        async def upd(vm):
            self.calls.append("update " + vm.name)

        async def rem(name, guivm):
            self.calls.append("remove " + name)

        for name, func in (("update_appmenus", upd), ("remove_appmenus", rem)):
            p = mock.patch.object(self.ext, name, func)
            p.start()
            self.addCleanup(p.stop)
        self.appvm.template_for_dispvms = True
        self.app.vmm.offline_mode = False
        patches = [
            mock.patch("qubes.storage.Storage"),
            mock.patch("os.makedirs"), mock.patch("os.symlink"),
            mock.patch("shutil.rmtree"),
            mock.patch("qubes.vm.qubesvm.QubesVM.is_halted",
                       return_value=True),
            mock.patch("qubes.vm.qubesvm.QubesVM.is_running",
                       return_value=False),
        ]
        ms = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)
        ms[0].return_value.create.side_effect = self.mock_coro
        ms[0].return_value.remove.side_effect = self.mock_coro

    def settle(self):
        async def spin():
            import asyncio
            for _ in range(5):
                await asyncio.sleep(0)
        self.loop.run_until_complete(spin())

    def new_disp(self, **kwargs):
        orig_getitem = self.app.domains.__getitem__
        self.events = []
        orig_fire = qubes.vm.dispvm.DispVM.fire_event
        test = self

        def fire(vm, event, *a, **kw):
            test.events.append(event)
            return orig_fire(vm, event, *a, **kw)
        p = mock.patch.object(qubes.vm.dispvm.DispVM, "fire_event", fire)
        p.start()
        self.addCleanup(p.stop)
        self.app.domains.get_new_unused_dispid = lambda: 42
        vm = self.loop.run_until_complete(
            qubes.vm.dispvm.DispVM.from_appvm(self.appvm, **kwargs))
        self.settle()
        return vm

    def remove(self, vm):
        self.loop.run_until_complete(vm.remove_from_disk())
        self.settle()

    def report(self, what):
        print("\n[%s] %s: %s" % (EXPECT, what, self.calls))

    def test_10_normal_disposable(self):
        vm = self.new_disp()
        self.assertTrue(vm.auto_cleanup)
        self.remove(vm)
        self.report("normal disposable lifecycle")
        print("events:", [e for e in self.events if not e.startswith("property-pre") and "feature-pre" not in e])
        if EXPECT == "post":
            self.assertEqual(self.calls, [])
        else:
            self.assertIn("remove disp42", self.calls)
            self.assertIn("update disp42", self.calls)

    def test_12_normal_disposable_template_has_menu_items(self):
        self.appvm.features["menu-items"] = "xterm.desktop"
        self.settle()
        self.calls.clear()
        vm = self.new_disp()
        self.remove(vm)
        self.report("normal disposable, template has menu-items feature")
        print("events:", [e for e in self.events if "feature-set" in e or "label" in e])
        if EXPECT == "post":
            self.assertEqual(self.calls, [])
        else:
            self.assertEqual(self.calls, ["update disp42", "update disp42", "remove disp42"])

    def test_11_preload_mark(self):
        self.appvm.features["supported-rpc.qubes.WaitForRunningSystem"] = True
        self.appvm.features["supported-rpc.qubes.WaitForSession"] = True
        p = mock.patch("qubes.vm.qubesvm.QubesVM.start",
                       side_effect=self.mock_coro)
        p.start()
        self.addCleanup(p.stop)
        self.appvm.features["preload-dispvm-max"] = "1"
        self.settle()
        self.calls.clear()
        vm = self.new_disp(preload=True)
        self.assertTrue(vm.features.get("internal", False))
        self.assertTrue(vm.is_preload)
        del vm.features["internal"]      # what use_preload() does
        self.settle()
        self.remove(vm)
        self.report("preloaded disposable (create, mark, unmark, remove)")
        if EXPECT == "post":
            self.assertEqual(self.calls, [])
        else:
            self.assertEqual(sorted(self.calls), ["remove disp42"] * 2 + ["update disp42"] * 2)

    def test_20_named_then_auto_cleanup(self):
        vm = self.app.add_new_vm(qubes.vm.dispvm.DispVM, name="named",
                                 dispid=77, template=self.appvm, label="red")
        self.loop.run_until_complete(vm.create_on_disk())
        self.settle()
        self.assertIn("update named", self.calls)
        vm.auto_cleanup = True
        self.settle()
        self.calls.clear()
        self.remove(vm)
        self.report("named disposable switched to auto_cleanup, removed")
        self.assertEqual(self.calls, ["remove named"])

    def test_21_auto_cleanup_switched_off(self):
        vm = self.new_disp()
        self.calls.clear()
        vm.auto_cleanup = False
        vm.label = "green"
        self.settle()
        self.assertIn("update disp42", self.calls)   # may get menus now
        vm.auto_cleanup = True
        self.settle()
        self.calls.clear()
        self.remove(vm)
        self.report("auto-cleanup off, label change, on again, removed")
        self.assertEqual(self.calls, ["remove disp42"])

    def test_22_property_reset(self):
        vm = self.new_disp()
        self.calls.clear()
        del vm.auto_cleanup          # property-reset: back to default False
        self.assertFalse(vm.auto_cleanup)
        self.remove(vm)
        self.report("auto_cleanup reset to default, removed")
        self.assertEqual(self.calls, ["remove disp42"])

    def test_23_name_reuse_by_named(self):
        vm = self.new_disp()
        # disposable vanishes without domain-remove-from-disk
        self.app.domains.pop(vm.name)
        self.app.domains.pop(vm)
        vm.close()
        self.calls.clear()
        vm2 = self.app.add_new_vm(qubes.vm.dispvm.DispVM, name="disp42",
                                  dispid=42, template=self.appvm, label="red")
        self.loop.run_until_complete(vm2.create_on_disk())
        self.settle()
        self.remove(vm2)
        self.report("stale name reused by a named disposable")
        self.assertEqual(self.calls, ["update disp42", "remove disp42"])


# do not re-run the inherited core-admin tests here
for _n in [n for n in dir(base.TC_00_DispVM) if n.startswith("test_")]:
    setattr(TC_Real, _n, None)
del base.TC_00_DispVM
