# pb-dom0mgmt: pytest for R4.3 QubesVM.get_power_state() libvirt round trips.
# Run with PYTHONPATH=<stub>:<qubes-core-admin release4.3 checkout>
import types

import libvirt
import pytest

import qubes.vm.qubesvm


class FakeDomain:
    def __init__(self, active, state):
        self.active, self._state, self.calls = active, state, []

    def isActive(self):
        self.calls.append('isActive')
        return self.active

    def state(self):
        self.calls.append('state')
        return [self._state, 0]


def fake_vm(dom):
    return types.SimpleNamespace(
        app=types.SimpleNamespace(vmm=types.SimpleNamespace(offline_mode=False)),
        _libvirt_domain=dom, libvirt_domain=dom, is_fully_usable=lambda: True)


@pytest.mark.parametrize('active,state,expected', [
    (True, libvirt.VIR_DOMAIN_RUNNING, 'Running'),
    (True, libvirt.VIR_DOMAIN_PAUSED, 'Paused'),
    (True, libvirt.VIR_DOMAIN_CRASHED, 'Crashed'),
    (True, libvirt.VIR_DOMAIN_SHUTDOWN, 'Halting'),
    (True, libvirt.VIR_DOMAIN_SHUTOFF, 'Dying'),
    (True, libvirt.VIR_DOMAIN_PMSUSPENDED, 'Suspended'),
    (False, libvirt.VIR_DOMAIN_SHUTOFF, 'Halted'),
])
def test_power_state_value_and_round_trips(active, state, expected):
    dom = FakeDomain(active, state)
    assert qubes.vm.qubesvm.QubesVM.get_power_state(fake_vm(dom)) == expected
    # one isActive() plus at most one state() snapshot per query
    assert dom.calls.count('state') <= 1, dom.calls
    assert len(dom.calls) <= 2, dom.calls
