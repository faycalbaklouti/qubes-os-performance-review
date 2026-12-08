p = "db/qubesappmenusext/__init__.py"
s = open(p).read()
old = """    @qubes.ext.handler('domain-create-on-disk')
    async def create_on_disk(self, vm, event):
        await self.update_appmenus(vm)
"""
new = """    @qubes.ext.handler('domain-create-on-disk')
    async def create_on_disk(self, vm, event):
        if getattr(vm, 'auto_cleanup', False):
            # Do not delay starting a disposable. Its menu update was already
            # scheduled when its label was cloned from the disposable
            # template; removal waits for pending tasks.
            self.collect_done_tasks(vm)
            if not self.vm_tasks.get(vm.name):
                self.vm_tasks[vm.name].append(
                    asyncio.ensure_future(self.update_appmenus(vm)))
            return
        await self.update_appmenus(vm)
"""
assert s.count(old) == 1
open(p, "w").write(s.replace(old, new))
