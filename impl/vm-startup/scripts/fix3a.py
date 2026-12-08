import sys

path = sys.argv[1]
s = open(path).read()


def sub(old, new, count=1):
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


sub('''from qubes.utils import sanitize_stderr_for_log


class AppmenusExtension''', '''from qubes.utils import sanitize_stderr_for_log


def is_auto_cleanup_dispvm(vm):
    """Disposable removed on shutdown. qvm-appmenus does not create menu
    entries or icons for it, see qubesappmenus.Appmenus.appmenus_create()"""
    return vm.klass == 'DispVM' and getattr(vm, 'auto_cleanup', False)


class AppmenusExtension''')

sub('''    async def create_on_disk(self, vm, event):
        await self.update_appmenus(vm)
''', '''    async def create_on_disk(self, vm, event):
        if is_auto_cleanup_dispvm(vm):
            return
        await self.update_appmenus(vm)
''')

# label_setter, the first provides_network_setter, on_feature_set_menu_items
# and on_feature_del_internal only schedule an update
for header in (
        "    @qubes.ext.handler('property-set:label')\n"
        "    def label_setter(self, vm, event, **kwargs):\n",
        "    @qubes.ext.handler('property-set:provides_network')\n"
        "    def provides_network_setter(self, vm, event, **kwargs):\n",
        "    @qubes.ext.handler('domain-feature-set:menu-items')\n"
        "    def on_feature_set_menu_items(self, vm, event, feature,\n"
        "            value, oldvalue=None):\n",
        "    @qubes.ext.handler('domain-feature-delete:internal')\n"
        "    def on_feature_del_internal(self, vm, event, feature):\n",
):
    sub(header + '''        if vm.app.vmm.offline_mode:
            return
        self.collect_done_tasks(vm)
''', header + '''        if vm.app.vmm.offline_mode:
            return
        if is_auto_cleanup_dispvm(vm):
            return
        self.collect_done_tasks(vm)
''')

sub('''            self.vm_tasks[vm.name].append(
                asyncio.ensure_future(self.remove_appmenus(vm.name, oldvalue)))
        self.vm_tasks[vm.name].append(
            asyncio.ensure_future(self.update_appmenus(vm)))
''', '''            self.vm_tasks[vm.name].append(
                asyncio.ensure_future(self.remove_appmenus(vm.name, oldvalue)))
        if not is_auto_cleanup_dispvm(vm):
            self.vm_tasks[vm.name].append(
                asyncio.ensure_future(self.update_appmenus(vm)))
''')

open(path, 'w').write(s)
