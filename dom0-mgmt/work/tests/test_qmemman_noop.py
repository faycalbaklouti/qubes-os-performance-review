# pb-dom0mgmt: pytest for qmemman do_balance() no-op target rewrites.
# Run with PYTHONPATH=<stub>:<qubes-core-admin checkout>
import pytest

import qubes.config
import qubes.qmemman.algo as algo
import qubes.qmemman.systemstate as sst

MiB = 1024 * 1024


class FakeXC:
    def __init__(self, doms, free_mib):
        self.doms = doms
        self.free_mib = free_mib
        self.calls = []

    def physinfo(self):
        return {'total_memory': 24 * 1024 * 1024, 'free_memory': self.free_mib * 1024}

    def domain_getinfo(self, *args):
        return [{'domid': int(d), 'paused': 0, 'mem_kb': kb} for d, kb in self.doms.items()]

    def domain_setmaxmem(self, domid, kb):
        self.calls.append(('setmaxmem', domid, kb))

    def domain_set_target_mem(self, domid, kb):
        self.calls.append(('set_target_mem', domid, kb))


class FakeXS:
    def __init__(self, data):
        self.data = dict(data)
        self.writes = []

    def read(self, _tx, path):
        v = self.data.get(path)
        return None if v is None else v.encode()

    def write(self, _tx, path, value):
        self.writes.append(path)
        self.data[path] = value


def make_state(tmp_path, monkeypatch, *, free_mib, maxmem_mib, last_target_mib, used_mib):
    monkeypatch.setattr(qubes.config, 'qmemman_avail_mem_file', str(tmp_path / 'avail'))
    ss = sst.SystemState()
    xs_data = {}
    xc_doms = {}
    for domid in ('1', '2', '3'):
        xs_data['/local/domain/%s/memory/hotplug-max' % domid] = str(maxmem_mib * 1024)
        # domain currently holds what it was last given (minus the 16 MiB Xen view offset)
        xc_doms[domid] = (last_target_mib - 16) * 1024
    ss.xc = FakeXC(xc_doms, free_mib)
    ss.xs = FakeXS(xs_data)
    ss.all_phys_mem = 24 * 1024 * MiB
    for domid in ('1', '2', '3'):
        ss.add_domain(domid)
        ss.dom_dict[domid].last_target = last_target_mib * MiB
        ss.dom_dict[domid].mem_used = used_mib * MiB
    return ss


def test_balance_with_unassignable_free_memory_does_not_rewrite_targets(tmp_path, monkeypatch):
    # every qube is already at its maxmem and Xen still has 2.6 GiB free that nobody can take
    # (the live lab state on 2026-12-08); the balance is "significant" only because of free memory
    ss = make_state(tmp_path, monkeypatch, free_mib=2675, maxmem_mib=1500,
                    last_target_mib=1500, used_mib=300)
    ss.refresh_mem_actual()
    xenfree = ss.get_free_xen_mem()
    reqs = algo.balance(xenfree - sst.XEN_FREE_MEM_LEFT, ss.dom_dict)
    assert reqs and all(mem == ss.dom_dict[d].last_target for d, mem in reqs)
    assert ss.is_balance_req_significant(reqs, xenfree)
    ss.do_balance()
    assert ss.xs.writes == [], 'unchanged targets were rewritten to xenstore'
    assert ss.xc.calls == [], 'unchanged targets were re-sent to Xen'
    assert (tmp_path / 'avail').exists(), 'available-memory file must still be updated'


def test_balance_still_writes_changed_targets(tmp_path, monkeypatch):
    # regression guard: qubes below their maxmem with free memory available must still grow
    ss = make_state(tmp_path, monkeypatch, free_mib=2675, maxmem_mib=4000,
                    last_target_mib=1500, used_mib=300)
    ss.do_balance()
    written = sorted(p for p in ss.xs.writes if p.endswith('/memory/target'))
    assert written == ['/local/domain/%s/memory/target' % d for d in ('1', '2', '3')]
    for d in ('1', '2', '3'):
        assert ss.dom_dict[d].last_target > 1500 * MiB


class CountingXS(FakeXS):
    def __init__(self, data):
        super().__init__(data)
        self.reads = []

    def read(self, tx, path):
        self.reads.append(path)
        return super().read(tx, path)


def test_refresh_reads_static_max_only_without_hotplug_max(tmp_path, monkeypatch):
    ss = make_state(tmp_path, monkeypatch, free_mib=100, maxmem_mib=4000,
                    last_target_mib=1500, used_mib=300)
    # domain 3 has no memory hotplug: only static-max
    data = dict(ss.xs.data)
    del data['/local/domain/3/memory/hotplug-max']
    data['/local/domain/3/memory/static-max'] = str(2000 * 1024)
    ss.xs = CountingXS(data)
    ss.refresh_mem_actual()
    assert ss.dom_dict['1'].mem_max == 4000 * MiB and ss.dom_dict['1'].use_hotplug
    assert ss.dom_dict['3'].mem_max == 2000 * MiB and not ss.dom_dict['3'].use_hotplug
    static_reads = [p for p in ss.xs.reads if p.endswith('/static-max')]
    assert static_reads == ['/local/domain/3/memory/static-max'], static_reads
