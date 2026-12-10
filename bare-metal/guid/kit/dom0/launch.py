#!/usr/bin/python3
"""usage: launch.py QUBE KDE    (as the desktop user, inside launch.sh's private mount namespace; KDE is 0 or 1)

Starts qubes-guid for QUBE with qvm-start-daemon's own code (DAEMONLauncher.start_gui_for_vm), so the argv, the
-C config file and the monitor layout are what the session's watcher would use. The binary is whatever
/usr/bin/qubes-guid is in this namespace. Prints the argv and the exit status of the first qubes-guid process,
which exits 0 once its daemonized child has connected to the GUI agent.
"""
import asyncio
import json
import sys

import qubesadmin
from qubesadmin.tools import qvm_start_daemon


async def main(name, kde):
    app = qubesadmin.Qubes()
    vm = app.domains[name]
    launcher = qvm_start_daemon.DAEMONLauncher(app, ['guivm'], vm_names=[name], kde=kde)
    started = []
    original = asyncio.create_subprocess_exec

    async def recording_exec(*args, **kwargs):
        proc = await original(*args, **kwargs)
        started.append((args, proc))
        return proc

    asyncio.create_subprocess_exec = recording_exec
    try:
        await launcher.start_gui_for_vm(vm)
    finally:
        asyncio.create_subprocess_exec = original
    if not started:
        sys.exit('LAUNCH nothing was started for %s (xid %s)' % (name, vm.xid))
    for args, proc in started:
        rc = await proc.wait()
        print('LAUNCH argv=%s parent_exit=%d' % (json.dumps(list(args)), rc), flush=True)


asyncio.run(main(sys.argv[1], sys.argv[2] == '1'))
