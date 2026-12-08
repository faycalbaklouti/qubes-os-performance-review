"""Out-of-tree test for the release4.3 backport of the qubesappmenusext
changes (release4.3 has no extension test scaffolding in qubesappmenus/tests.py).

R43_TREE: checkout of qubes-desktop-linux-common to test.
"""
import asyncio
import functools
import os
import sys
import types
import unittest
import unittest.mock

sys.path.insert(0, os.environ['R43_TREE'])
qubes_module = types.ModuleType('qubes')
qubes_ext_module = types.ModuleType('qubes.ext')
qubes_utils_module = types.ModuleType('qubes.utils')
qubes_ext_module.handler = lambda *args, **kwargs: (lambda func: func)
qubes_ext_module.Extension = object
qubes_utils_module.sanitize_stderr_for_log = lambda stderr: stderr
qubes_module.ext = qubes_ext_module
sys.modules['qubes'] = qubes_module
sys.modules['qubes.ext'] = qubes_ext_module
sys.modules['qubes.utils'] = qubes_utils_module
import qubesappmenusext  # noqa: E402

assert qubesappmenusext.__file__.startswith(os.environ['R43_TREE'])


class VMM:
    offline_mode = False


class App:
    vmm = VMM()


class VM:
    app = App()

    def __init__(self, klass='AppVM', auto_cleanup=False, name='disp5'):
        self.name = name
        self.klass = klass
        if klass == 'DispVM':
            self.auto_cleanup = auto_cleanup
        self.guivm = 'dom0'
        self.features = {'appmenus-dispvm': '1'}


class TC_00_R43Extension(unittest.TestCase):
    def scheduled(self, callback, ext=None):
        ext = ext or qubesappmenusext.AppmenusExtension()
        update = unittest.mock.Mock(return_value='update-task')
        remove = unittest.mock.Mock(return_value='remove-task')
        with unittest.mock.patch.object(ext, 'update_appmenus', update), \
                unittest.mock.patch.object(ext, 'remove_appmenus', remove), \
                unittest.mock.patch('asyncio.ensure_future'):
            callback(ext)
        return update.call_count, remove.call_count

    @staticmethod
    def update_handlers():
        return [
            lambda ext, vm: ext.label_setter(vm, 'property-set:label'),
            # release4.3: no template_for_dispvms check in this handler
            lambda ext, vm: ext.on_feature_del_appmenus_dispvm(
                vm, 'domain-feature-delete:appmenus-dispvm',
                'appmenus-dispvm'),
            # release4.3: the menu-items handler has this name, it shadows
            # the appmenus-dispvm one
            lambda ext, vm: ext.on_feature_set_appmenus_dispvm(
                vm, 'domain-feature-set:menu-items', 'menu-items', 'a'),
            lambda ext, vm: ext.on_feature_del_internal(
                vm, 'domain-feature-delete:internal', 'internal'),
        ]

    @staticmethod
    def remove_from_disk(ext, vm):
        with unittest.mock.patch.object(ext, 'collect_pending_tasks',
                unittest.mock.AsyncMock()), \
                unittest.mock.patch.object(ext, 'remove_appmenus',
                    unittest.mock.AsyncMock()) as remove:
            asyncio.run(ext.remove_from_disk(vm, 'domain-remove-from-disk'))
        return remove.await_count

    @staticmethod
    def removals(ext, vm):
        ext.on_feature_set_internal(vm, 'domain-feature-set:internal',
            'internal', True)
        ext.provides_network_setter(vm, 'property-set:guivm', 'guivm',
            'sys-gui', oldvalue='dom0')

    def test_000_auto_cleanup_dispvm_not_updated(self):
        vm = VM(klass='DispVM', auto_cleanup=True)
        for handler in self.update_handlers():
            self.assertEqual(self.scheduled(functools.partial(handler, vm=vm)),
                (0, 0))
        ext = qubesappmenusext.AppmenusExtension()
        with unittest.mock.patch.object(ext, 'update_appmenus',
                unittest.mock.AsyncMock()) as update:
            asyncio.run(ext.create_on_disk(vm, 'domain-create-on-disk'))
        self.assertEqual(update.await_count, 0)

    def test_001_named_dispvm_unchanged(self):
        for vm in (VM(klass='DispVM'), VM()):
            for handler in self.update_handlers():
                self.assertEqual(
                    self.scheduled(functools.partial(handler, vm=vm)), (1, 0))

    def test_002_auto_cleanup_dispvm_not_removed(self):
        ext = qubesappmenusext.AppmenusExtension()
        vm = VM(klass='DispVM', auto_cleanup=True)
        ext.on_domain_init(vm, 'domain-init')
        self.assertEqual(self.scheduled(
            functools.partial(self.removals, vm=vm), ext), (0, 0))
        self.assertEqual(self.remove_from_disk(ext, vm), 0)

    def test_003_named_dispvm_removed_name_reused(self):
        ext = qubesappmenusext.AppmenusExtension()
        named = VM(klass='DispVM')
        ext.on_domain_init(named, 'domain-init')
        new = VM(klass='DispVM', auto_cleanup=True)
        ext.on_domain_init(new, 'domain-init')
        self.assertEqual(self.scheduled(
            functools.partial(self.removals, vm=named), ext), (1, 2))
        self.assertEqual(self.remove_from_disk(ext, named), 1)
        self.assertEqual(self.remove_from_disk(ext, new), 0)

    def test_004_auto_cleanup_enabled_later_removed(self):
        ext = qubesappmenusext.AppmenusExtension()
        vm = VM(klass='DispVM')
        ext.on_domain_init(vm, 'domain-init')
        vm.auto_cleanup = True
        ext.on_auto_cleanup_change(vm, 'property-set:auto_cleanup',
            name='auto_cleanup', newvalue=True, oldvalue=False)
        self.assertEqual(self.remove_from_disk(ext, vm), 1)
