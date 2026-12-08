import qubesadmin
app = qubesadmin.Qubes()
classes = [c for c in app.list_deviceclass() if c != 'pci']
nonempty = []; n = 0; halted = 0
for vm in app.domains:
    if vm.is_running(): continue
    halted += 1
    for c in classes:
        for meth in ('Available', 'Attached'):
            n += 1
            r = app.qubesd_call(vm.name, f'admin.vm.device.{c}.{meth}')
            if r.strip(): nonempty.append((vm.name, c, meth, r[:80]))
print(f'classes={classes} halted_qubes={halted} calls={n} nonempty={len(nonempty)}', nonempty[:5])
