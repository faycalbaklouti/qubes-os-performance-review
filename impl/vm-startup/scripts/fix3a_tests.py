import sys

path = sys.argv[1]
s = open(path).read()


def sub(old, new, count=1):
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


sub('''import io
import os
''', '''import asyncio
import functools
import io
import os
''')

sub('''    def __init__(self, template_for_dispvms=False,
            appmenus_dispvm=False):
        self.name = 'test-ext-vm'
        self.template_for_dispvms = template_for_dispvms
        self.features = TestFeatures(self)
        if appmenus_dispvm:
            self.features['appmenus-dispvm'] = '1'
''', '''    def __init__(self, template_for_dispvms=False,
            appmenus_dispvm=False, klass='AppVM', auto_cleanup=False):
        self.name = 'test-ext-vm'
        self.klass = klass
        if klass == 'DispVM':
            self.auto_cleanup = auto_cleanup
        self.guivm = 'dom0'
        self.template_for_dispvms = template_for_dispvms
        self.features = TestFeatures(self)
        if appmenus_dispvm:
            self.features['appmenus-dispvm'] = '1'
''')

sub('''            ensure_future.assert_not_called()

    def test_000_appmenus_ext_template_for_dispvms_needs_feature(self):
''', '''            ensure_future.assert_not_called()

    def assertScheduled(self, callback, updates, removals):
        ext = qubesappmenusext.AppmenusExtension()
        update_appmenus = unittest.mock.Mock(return_value='update-task')
        remove_appmenus = unittest.mock.Mock(return_value='remove-task')
        with unittest.mock.patch.object(ext, 'update_appmenus',
                update_appmenus), \\
                unittest.mock.patch.object(ext, 'remove_appmenus',
                    remove_appmenus), \\
                unittest.mock.patch('asyncio.ensure_future'):
            callback(ext)
        self.assertEqual(update_appmenus.call_count, updates)
        self.assertEqual(remove_appmenus.call_count, removals)

    @staticmethod
    def update_handlers():
        """Handlers that schedule a menu update and nothing else"""
        return [
            lambda ext, vm: ext.label_setter(
                vm, 'property-set:label', name='label', newvalue='red'),
            lambda ext, vm: ext.on_feature_set_menu_items(
                vm, 'domain-feature-set:menu-items', 'menu-items',
                'org.gnome.Terminal.desktop'),
            lambda ext, vm: ext.on_feature_del_internal(
                vm, 'domain-feature-delete:internal', 'internal'),
        ]

    @staticmethod
    def set_guivm(ext, vm, oldvalue=None):
        # handler of property-set:guivm (named provides_network_setter)
        ext.provides_network_setter(vm, 'property-set:guivm', 'guivm',
            'sys-gui', oldvalue=oldvalue)

    @staticmethod
    def create_on_disk(vm):
        ext = qubesappmenusext.AppmenusExtension()
        with unittest.mock.patch.object(ext, 'update_appmenus',
                unittest.mock.AsyncMock()) as update_appmenus:
            asyncio.run(ext.create_on_disk(vm, 'domain-create-on-disk'))
        return update_appmenus.await_count

    def test_000_appmenus_ext_auto_cleanup_dispvm_create(self):
        # qvm-appmenus does not create anything for such disposable, do not
        # make the new disposable wait for it
        vm = TestAppmenusExtVM(klass='DispVM', auto_cleanup=True)
        self.assertEqual(self.create_on_disk(vm), 0)

    def test_000_appmenus_ext_auto_cleanup_dispvm_not_updated(self):
        vm = TestAppmenusExtVM(klass='DispVM', auto_cleanup=True)
        for handler in self.update_handlers():
            self.assertUpdateScheduled(functools.partial(handler, vm=vm),
                False)

    def test_000_appmenus_ext_auto_cleanup_dispvm_guivm(self):
        vm = TestAppmenusExtVM(klass='DispVM', auto_cleanup=True)
        self.assertScheduled(functools.partial(self.set_guivm, vm=vm),
            updates=0, removals=0)
        # menus in the previous GUI qube are still removed
        self.assertScheduled(
            functools.partial(self.set_guivm, vm=vm, oldvalue='dom0'),
            updates=0, removals=1)

    def test_000_appmenus_ext_named_dispvm_updated(self):
        for vm in (TestAppmenusExtVM(klass='DispVM', auto_cleanup=False),
                   TestAppmenusExtVM(klass='AppVM')):
            self.assertEqual(self.create_on_disk(vm), 1)
            for handler in self.update_handlers():
                self.assertUpdateScheduled(functools.partial(handler, vm=vm),
                    True)
            self.assertScheduled(
                functools.partial(self.set_guivm, vm=vm, oldvalue='dom0'),
                updates=1, removals=1)

    def test_000_appmenus_ext_template_for_dispvms_needs_feature(self):
''')

open(path, 'w').write(s)
