import sys

path = sys.argv[1]
s = open(path).read()


def sub(old, new, count=1):
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


sub('''    def __init__(self, template_for_dispvms=False,
            appmenus_dispvm=False, klass='AppVM', auto_cleanup=False):
        self.name = 'test-ext-vm'
''', '''    def __init__(self, template_for_dispvms=False,
            appmenus_dispvm=False, klass='AppVM', auto_cleanup=False,
            name='test-ext-vm'):
        self.name = name
''')

sub('''    def test_000_appmenus_ext_template_for_dispvms_needs_feature(self):
''', '''    @staticmethod
    def remove_from_disk(ext, vm):
        with unittest.mock.patch.object(ext, 'collect_pending_tasks',
                unittest.mock.AsyncMock()), \\
                unittest.mock.patch.object(ext, 'remove_appmenus',
                    unittest.mock.AsyncMock()) as remove_appmenus:
            asyncio.run(ext.remove_from_disk(vm, 'domain-remove-from-disk'))
        return remove_appmenus.await_count

    @staticmethod
    def removals_scheduled(ext, vm):
        remove_appmenus = unittest.mock.Mock(return_value='remove-task')
        with unittest.mock.patch.object(ext, 'remove_appmenus',
                remove_appmenus), \\
                unittest.mock.patch.object(ext, 'update_appmenus'), \\
                unittest.mock.patch('asyncio.ensure_future'):
            # preloaded disposable is marked as internal
            ext.on_feature_set_internal(vm, 'domain-feature-set:internal',
                'internal', True)
            TC_00_Appmenus.set_guivm(ext, vm, oldvalue='dom0')
        return remove_appmenus.call_count

    def test_000_appmenus_ext_auto_cleanup_dispvm_not_removed(self):
        # created as auto-cleanup disposable, it never had menu entries
        ext = qubesappmenusext.AppmenusExtension()
        vm = TestAppmenusExtVM(klass='DispVM', auto_cleanup=True)
        ext.on_domain_init(vm, 'domain-init')
        self.assertEqual(self.removals_scheduled(ext, vm), 0)
        self.assertEqual(self.remove_from_disk(ext, vm), 0)
        # a new qube with the same name may have menus
        appvm = TestAppmenusExtVM(klass='AppVM')
        ext.on_domain_init(appvm, 'domain-init')
        self.assertEqual(self.remove_from_disk(ext, appvm), 1)

    def test_000_appmenus_ext_dispvm_removed_if_it_may_have_menus(self):
        ext = qubesappmenusext.AppmenusExtension()
        named = TestAppmenusExtVM(klass='DispVM', name='named')
        appvm = TestAppmenusExtVM(klass='AppVM', name='appvm')
        # created with auto_cleanup=False, enabled later
        enabled = TestAppmenusExtVM(klass='DispVM', name='enabled')
        # auto_cleanup disabled and enabled again
        toggled = TestAppmenusExtVM(klass='DispVM', auto_cleanup=True,
            name='toggled')
        # loaded from qubes.xml, domain-init not seen (qubesd restart)
        loaded = TestAppmenusExtVM(klass='DispVM', auto_cleanup=True,
            name='loaded')
        for vm in (named, appvm, enabled, toggled):
            ext.on_domain_init(vm, 'domain-init')
        enabled.auto_cleanup = True
        ext.on_auto_cleanup_change(enabled, 'property-set:auto_cleanup',
            name='auto_cleanup', newvalue=True, oldvalue=False)
        toggled.auto_cleanup = False
        ext.on_auto_cleanup_change(toggled, 'property-set:auto_cleanup',
            name='auto_cleanup', newvalue=False, oldvalue=True)
        toggled.auto_cleanup = True
        ext.on_auto_cleanup_change(toggled, 'property-set:auto_cleanup',
            name='auto_cleanup', newvalue=True, oldvalue=False)
        for vm in (named, appvm, enabled, toggled, loaded):
            self.assertEqual(self.removals_scheduled(ext, vm), 2, vm.name)
            self.assertEqual(self.remove_from_disk(ext, vm), 1, vm.name)

    def test_000_appmenus_ext_template_for_dispvms_needs_feature(self):
''')

open(path, 'w').write(s)
