import sys

ext_path, tests_path, mode = sys.argv[1], sys.argv[2], sys.argv[3]


def edit(path, pairs):
    s = open(path).read()
    for old, new in pairs:
        assert s.count(old) == 1, (path, old, s.count(old))
        s = s.replace(old, new)
    open(path, 'w').write(s)


if mode in ('tests', 'all'):
    edit(tests_path, [('''    def test_000_appmenus_ext_template_for_dispvms_needs_feature(self):
''', '''    def test_000_appmenus_ext_named_dispvm_removed_name_reused(self):
        # a named qube is still being removed when a new auto-cleanup
        # disposable gets the same name
        ext = qubesappmenusext.AppmenusExtension()
        named = TestAppmenusExtVM(klass='DispVM', name='disp5')
        ext.on_domain_init(named, 'domain-init')
        new = TestAppmenusExtVM(klass='DispVM', auto_cleanup=True,
            name='disp5')
        ext.on_domain_init(new, 'domain-init')
        self.assertEqual(self.removals_scheduled(ext, named), 2)
        self.assertEqual(self.remove_from_disk(ext, named), 1)
        self.assertEqual(self.remove_from_disk(ext, new), 0)

    def test_000_appmenus_ext_template_for_dispvms_needs_feature(self):
''')])

if mode in ('code', 'all'):
    edit(ext_path, [
        ('''    @qubes.ext.handler('domain-init')
    def on_domain_init(self, vm, event, **kwargs):
''', '''    def has_no_appmenus(self, vm):
        return is_auto_cleanup_dispvm(vm) and \\
            vm.name in self.vms_without_appmenus

    @qubes.ext.handler('domain-init')
    def on_domain_init(self, vm, event, **kwargs):
'''),
        ('''        await self.collect_pending_tasks(vm)
        if vm.name in self.vms_without_appmenus:
            self.vms_without_appmenus.discard(vm.name)
            return
''', '''        await self.collect_pending_tasks(vm)
        if self.has_no_appmenus(vm):
            self.vms_without_appmenus.discard(vm.name)
            return
'''),
        ('''        if oldvalue and oldvalue != newvalue and \\
                vm.name not in self.vms_without_appmenus:
''', '''        if oldvalue and oldvalue != newvalue and \\
                not self.has_no_appmenus(vm):
'''),
        ('''        if vm.app.vmm.offline_mode:
            return
        if vm.name in self.vms_without_appmenus:
            return
''', '''        if vm.app.vmm.offline_mode:
            return
        if self.has_no_appmenus(vm):
            return
'''),
    ])
