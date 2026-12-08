import types, libvirt
import qubes.vm.qubesvm as q
Q = q.QubesVM
class Dom:
    def __init__(s): s.calls=[]
    def isActive(s): s.calls.append("isActive"); return True
    def state(s): s.calls.append("state"); return [libvirt.VIR_DOMAIN_RUNNING,0]
    def ID(s): s.calls.append("ID(local,no RPC)"); return 5
class VM:
    name = "nonexistent-x"
    app = types.SimpleNamespace(vmm=types.SimpleNamespace(offline_mode=False))
    def __init__(s): s._libvirt_domain = s.libvirt_domain = Dom()
    xid = property(lambda s: Q.xid._default(s))
    is_running = Q.is_running
    is_qrexec_running = Q.is_qrexec_running
    get_power_state = Q.get_power_state
    def is_fully_usable(s):  # what on_domain_is_fully_usable does when feature qrexec is set
        return s.is_qrexec_running()
v = VM(); print(v.get_power_state(), v.libvirt_domain.calls)
