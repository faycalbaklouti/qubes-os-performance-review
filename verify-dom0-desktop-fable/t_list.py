# Frozen qube list (cache off) vs dispatcher-maintained list; halted-qube device replies.
import asyncio, subprocess, time
import qubesadmin, qubesadmin.events
NAME = 'pb-verify-1'
a = qubesadmin.Qubes()                       # as qui-disk-space today: no dispatcher
before_a = set(vm.name for vm in a.domains)
b = qubesadmin.Qubes(); disp = qubesadmin.events.EventsDispatcher(b)   # as patched
before_b = set(vm.name for vm in b.domains)
def raw(dest, method):
    try:
        return qubesadmin.Qubes().qubesd_call(dest, method)
    except Exception as e:
        return 'EXC %s' % type(e).__name__
async def run(*cmd):
    p = await asyncio.create_subprocess_exec(*cmd); return await p.wait()
async def main():
    t = asyncio.ensure_future(disp.listen_for_events())
    await asyncio.sleep(1)
    assert NAME not in before_a
    rc = await run('qvm-create', '--class', 'AppVM', '--label', 'red', '--property', 'memory=400',
                   '--property', 'maxmem=1500', '--property', 'netvm=', NAME)
    await asyncio.sleep(2)
    fresh = set(vm.name for vm in qubesadmin.Qubes().domains)
    print('qvm-create rc', rc, '| fresh client sees it:', NAME in fresh)
    print('A cache-off long-lived client sees new qube:', NAME in set(vm.name for vm in a.domains),
          '| list size before/after:', len(before_a), len(list(a.domains)))
    print('B dispatcher client sees new qube:', NAME in set(vm.name for vm in b.domains))
    print('B cached state of new qube:', b.domains[NAME]._power_state_cache)
    # halted-qube device replies
    for cls in ('block', 'usb', 'mic'):
        print('halted %s Available=%r Attached=%r' % (cls, raw(NAME, 'admin.vm.device.%s.Available' % cls),
              raw(NAME, 'admin.vm.device.%s.Attached' % cls)))
    # emulate the dom0 qubesdb state left behind when a qube shuts down with the mic attached
    key = '/audio-input-config/' + NAME
    print('qubesdb-write rc', await run('qubesdb-write', key, '1'))
    print('halted mic Attached with %s=1 -> %r' % (key, raw(NAME, 'admin.vm.device.mic.Attached')))
    print('client is_running():', qubesadmin.Qubes().domains[NAME].is_running())
    print('qubesdb-rm rc', await run('qubesdb-rm', key))
    print('halted mic Attached after rm -> %r' % (raw(NAME, 'admin.vm.device.mic.Attached'),))
    rc = await run('qvm-remove', '-f', NAME)
    await asyncio.sleep(2)
    fresh = set(vm.name for vm in qubesadmin.Qubes().domains)
    print('qvm-remove rc', rc, '| fresh client still sees it:', NAME in fresh)
    print('A cache-off client still lists removed qube:', NAME in set(vm.name for vm in a.domains))
    print('B dispatcher client still lists removed qube:', NAME in set(vm.name for vm in b.domains))
    t.cancel()
asyncio.run(main())
