"""Ad-hoc evidence (not committed): count app-menu calls the extension makes
for disposable lifecycles, using the handler order core-admin uses
(domain-init, feature copies, mark_preload, create_on_disk, use_preload,
removal). Run with the extension under test first on sys.path, plus the
qubes stub from qubesappmenus/tests.py."""
import asyncio
import sys
import unittest.mock

sys.path.insert(0, sys.argv[1])
import qubesappmenus.tests  # installs the qubes stub module if needed
import qubesappmenusext

VM = qubesappmenus.tests.TestAppmenusExtVM


def lifecycle(template_menu_items, preload, klass='DispVM',
              auto_cleanup=True):
    ext = qubesappmenusext.AppmenusExtension()
    calls = []

    async def update(vm):
        calls.append('update')

    async def remove(name, guivm):
        calls.append('remove')

    vm = VM(klass=klass, auto_cleanup=auto_cleanup, name='disp1')

    async def run():
        with unittest.mock.patch.object(ext, 'update_appmenus', update), \
                unittest.mock.patch.object(ext, 'remove_appmenus', remove):
            if hasattr(ext, 'on_domain_init'):
                ext.on_domain_init(vm, 'domain-init')
            if template_menu_items:
                ext.on_feature_set_menu_items(
                    vm, 'domain-feature-set:menu-items', 'menu-items', 'a')
            if preload:
                ext.on_feature_set_internal(
                    vm, 'domain-feature-set:internal', 'internal', True)
            await ext.create_on_disk(vm, 'domain-create-on-disk')
            if preload:
                ext.on_feature_del_internal(
                    vm, 'domain-feature-delete:internal', 'internal')
            await asyncio.sleep(0)
            await ext.remove_from_disk(vm, 'domain-remove-from-disk')
    asyncio.run(run())
    return calls


for name, args in (
        ('disposable, template with menu-items', (True, False)),
        ('disposable, template without menu-items', (False, False)),
        ('preload, template with menu-items', (True, True)),
        ('preload, template without menu-items', (False, True)),
        ('named disposable (auto_cleanup=False)', (True, False, 'DispVM',
                                                   False)),
):
    calls = lifecycle(*args)
    print('{:42} {} calls: {}'.format(name, len(calls), ', '.join(calls)))
