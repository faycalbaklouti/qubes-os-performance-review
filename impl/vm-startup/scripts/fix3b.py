import sys

path = sys.argv[1]
s = open(path).read()


def sub(old, new, count=1):
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


sub('''        self.log = logging.getLogger('appmenus')
        self.vm_tasks = defaultdict(list)
''', '''        self.log = logging.getLogger('appmenus')
        self.vm_tasks = defaultdict(list)
        # Names of disposables created with auto_cleanup=True, which did not
        # change since: they never had menu entries, nothing to remove.
        self.vms_without_appmenus = set()
''')

sub('''    @qubes.ext.handler('domain-create-on-disk')
    async def create_on_disk(self, vm, event):
''', '''    @qubes.ext.handler('domain-init')
    def on_domain_init(self, vm, event, **kwargs):
        if is_auto_cleanup_dispvm(vm):
            self.vms_without_appmenus.add(vm.name)
        else:
            self.vms_without_appmenus.discard(vm.name)

    @qubes.ext.handler('property-set:auto_cleanup',
                       'property-reset:auto_cleanup')
    def on_auto_cleanup_change(self, vm, event, **kwargs):
        self.vms_without_appmenus.discard(vm.name)

    @qubes.ext.handler('domain-create-on-disk')
    async def create_on_disk(self, vm, event):
''')

sub('''        await self.collect_pending_tasks(vm)
        await self.remove_appmenus(vm.name, vm.guivm)
''', '''        await self.collect_pending_tasks(vm)
        if vm.name in self.vms_without_appmenus:
            self.vms_without_appmenus.discard(vm.name)
            return
        await self.remove_appmenus(vm.name, vm.guivm)
''')

sub('''        self.collect_done_tasks(vm)
        if oldvalue and oldvalue != newvalue:
            self.vm_tasks[vm.name].append(
                asyncio.ensure_future(self.remove_appmenus(vm.name, oldvalue)))
''', '''        self.collect_done_tasks(vm)
        if oldvalue and oldvalue != newvalue and \\
                vm.name not in self.vms_without_appmenus:
            self.vm_tasks[vm.name].append(
                asyncio.ensure_future(self.remove_appmenus(vm.name, oldvalue)))
''')

sub('''    def on_feature_set_internal(self, vm, event, feature, value,
            oldvalue=None):
        if vm.app.vmm.offline_mode:
            return
        self.collect_done_tasks(vm)
''', '''    def on_feature_set_internal(self, vm, event, feature, value,
            oldvalue=None):
        if vm.app.vmm.offline_mode:
            return
        if vm.name in self.vms_without_appmenus:
            return
        self.collect_done_tasks(vm)
''')

open(path, 'w').write(s)
