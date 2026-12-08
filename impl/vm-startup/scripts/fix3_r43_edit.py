import sys

path = sys.argv[1]
s = open(path).read()
for header in (
        "    @qubes.ext.handler('domain-feature-delete:appmenus-dispvm')\n"
        "    def on_feature_del_appmenus_dispvm(self, vm, event, feature):\n",
        "    @qubes.ext.handler('domain-feature-set:appmenus-dispvm')\n"
        "    def on_feature_set_appmenus_dispvm(self, vm, event, feature,\n"
        "            value, oldvalue=None):\n",
):
    old = header + '''        if vm.app.vmm.offline_mode:
            return
        self.collect_done_tasks(vm)
'''
    new = header + '''        if vm.app.vmm.offline_mode:
            return
        if is_auto_cleanup_dispvm(vm):
            return
        self.collect_done_tasks(vm)
'''
    assert s.count(old) == 1, (header, s.count(old))
    s = s.replace(old, new)
open(path, 'w').write(s)
