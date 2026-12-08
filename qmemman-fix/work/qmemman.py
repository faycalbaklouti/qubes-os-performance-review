#
# The Qubes OS Project, https://www.qubes-os.org/
#
# Copyright (C) 2022 Marek Marczykowski-Górecki
#                           <marmarek@invisiblethingslab.com>
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU General Public
# License as published by the Free Software Foundation; either
# version 2 of the License, or (at your option) any later version.
#
# This library is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU General Public
# License along with this library; if not, see <https://www.gnu.org/licenses/>.
import importlib
import os
import sys
import tempfile
import types
import unittest.mock

import qubes.config
import qubes.qmemman.domainstate
import qubes.qmemman.algo

import qubes.tests

MB = 1024 * 1024


def import_qmemman_module(name):
    """Import a module that needs the Xen python bindings.

    Outside of dom0 the bindings are usually missing; then import the module
    with empty stub modules, which are not left in sys.modules (other tests
    check there whether Xen is available).
    """
    try:
        return importlib.import_module(name)
    except ImportError:
        pass
    stubs = {
        mod: types.ModuleType(mod)
        for mod in ("xen", "xen.lowlevel", "xen.lowlevel.xc", "xen.lowlevel.xs")
    }
    stubs["xen"].lowlevel = stubs["xen.lowlevel"]
    stubs["xen.lowlevel"].xc = stubs["xen.lowlevel.xc"]
    stubs["xen.lowlevel"].xs = stubs["xen.lowlevel.xs"]
    saved = {mod: sys.modules.get(mod) for mod in stubs}
    sys.modules.update(stubs)
    try:
        return importlib.import_module(name)
    finally:
        for mod, orig in saved.items():
            if orig is None:
                del sys.modules[mod]
            else:
                sys.modules[mod] = orig


systemstate = import_qmemman_module("qubes.qmemman.systemstate")
qmemmand = import_qmemman_module("qubes.tools.qmemmand")


def construct_dominfo(
    domid,
    mem_used=None,
    mem_max=None,
    mem_actual=None,
    mem_current=0,
    last_target=0,
    use_hotplug=False,
):
    dom = qubes.qmemman.domainstate.DomainState(domid)
    dom.mem_used = mem_used
    dom.mem_max = mem_max
    dom.mem_actual = mem_actual
    dom.mem_current = mem_current
    dom.last_target = last_target
    dom.use_hotplug = use_hotplug
    return dom


class TC_00_Qmemman_algo(qubes.tests.QubesTestCase):
    def test_000_meminfo(self):
        self.assertEqual(
            qubes.qmemman.algo.sanitize_and_parse_meminfo(b"4096"), 4096 * 1024
        )
        self.assertIsNone(qubes.qmemman.algo.sanitize_and_parse_meminfo(b""))
        self.assertIsNone(
            qubes.qmemman.algo.sanitize_and_parse_meminfo(b"a4096")
        )
        self.assertIsNone(
            qubes.qmemman.algo.sanitize_and_parse_meminfo(b"4096a")
        )
        self.assertIsNone(
            qubes.qmemman.algo.sanitize_and_parse_meminfo(b"4096 1024")
        )
        self.assertIsNone(
            qubes.qmemman.algo.sanitize_and_parse_meminfo(b"4096\n1024")
        )

    def test_010_pref_mem_dom0(self):
        dom = qubes.qmemman.domainstate.DomainState("0")
        dom.mem_used = int(1024 * MB)
        dom.mem_max = int(4096 * MB)
        self.assertEqual(qubes.qmemman.algo.pref_mem(dom), int(1681.2 * MB))
        dom.mem_used = int(5000 * MB)
        self.assertEqual(qubes.qmemman.algo.pref_mem(dom), int(4096 * MB))

    def test_011_pref_mem_domU(self):  # pylint: disable=invalid-name
        dom = qubes.qmemman.domainstate.DomainState("10")
        dom.mem_used = int(1024 * MB)
        dom.mem_max = int(4096 * MB)
        self.assertEqual(qubes.qmemman.algo.pref_mem(dom), int(1331.2 * MB))
        dom.mem_used = int(5000 * MB)
        self.assertEqual(qubes.qmemman.algo.pref_mem(dom), int(4096 * MB))

    def test_020_needed_mem(self):
        dom = qubes.qmemman.domainstate.DomainState("10")
        dom.mem_used = int(1024 * MB)
        dom.mem_max = int(4096 * MB)
        dom.mem_actual = int(1024 * MB)
        self.assertEqual(qubes.qmemman.algo.needed_mem(dom), int(307.2 * MB))

        dom.mem_actual = int(2024 * MB)
        self.assertEqual(
            qubes.qmemman.algo.needed_mem(dom), int(-692.800001 * MB)
        )

    def test_100_balloon(self):
        domains = {
            "0": construct_dominfo(
                "0",
                mem_used=int(1024 * MB),
                mem_max=int(4096 * MB),
                mem_actual=int(1736 * MB),
                mem_current=int(1736 * MB),
            ),
            "1": construct_dominfo(
                "1",
                mem_used=int(1024 * MB),
                mem_max=int(4096 * MB),
                mem_actual=int(1536 * MB),
                mem_current=int(1536 * MB),
            ),
            # at pref_mem
            "2": construct_dominfo(
                "2",
                mem_used=int(4096 * MB),
                mem_max=int(4096 * MB),
                mem_actual=int(4096 * MB),
                mem_current=int(4096 * MB),
            ),
            # no meminfo at all
            "3": construct_dominfo(
                "3",
                mem_used=None,
                mem_max=int(4096 * MB),
                mem_actual=int(4096 * MB),
                mem_current=int(4096 * MB),
            ),
        }
        result = qubes.qmemman.algo.balloon(int(400 * MB), domains)
        expected = []
        self.assertEqual(result, expected)
        domains["1"].mem_used = int(512 * MB)

        result = qubes.qmemman.algo.balloon(int(400 * MB), domains)
        released = sum(domains[l[0]].mem_current - l[1] for l in result)
        expected = [("0", 1794242737), ("1", 1196296014)]
        self.assertGreater(released, int(400 * MB))
        # should be within about 5% margin
        self.assertLess(released - int(400 * MB), int(21 * MB))
        self.assertEqual(result, expected)

    def test_200_balance_when_enough_mem(self):
        domains = {
            "0": construct_dominfo(
                "0",
                mem_used=int(1024 * MB),
                mem_max=int(4096 * MB),
                mem_actual=int(1736 * MB),
                mem_current=int(1736 * MB),
            ),
            "1": construct_dominfo(
                "1",
                mem_used=int(1024 * MB),
                mem_max=int(4096 * MB),
                mem_actual=int(1536 * MB),
                mem_current=int(1536 * MB),
            ),
            # at maxmem
            "2": construct_dominfo(
                "2",
                mem_used=int(4096 * MB),
                mem_max=int(4096 * MB),
                mem_actual=int(4096 * MB),
                mem_current=int(4096 * MB),
            ),
            # no meminfo at all
            "3": construct_dominfo(
                "3",
                mem_used=None,
                mem_max=int(4096 * MB),
                mem_actual=int(4096 * MB),
                mem_current=int(4096 * MB),
            ),
            # at pref_mem, but can get more
            "4": construct_dominfo(
                "4",
                mem_used=int(1536 * MB),
                mem_max=int(4096 * MB),
                mem_actual=int(1536 * MB),
                mem_current=int(1536 * MB),
            ),
            # low maxmem
            "5": construct_dominfo(
                "5",
                mem_used=int(512 * MB),
                mem_max=int(1024 * MB),
                mem_actual=int(768 * MB),
                mem_current=int(768 * MB),
            ),
        }
        total_pref_mem = sum(
            qubes.qmemman.algo.pref_mem(dom)
            for dom in domains.values()
            if dom.mem_used is not None
        )
        # xen_free_mem is ignored, use dummy 0 there
        result = qubes.qmemman.algo.balance_when_enough_mem(
            domains, 0, total_pref_mem, int(4096 * MB)
        )
        total_allocated = sum(l[1] - domains[l[0]].mem_actual for l in result)
        # FIXME: the current algo is broken here, thus +5%
        self.assertLess(total_allocated, int(4096 * MB) * 1.05)
        # should be no repeats
        self.assertEqual(
            len(result),
            len(set(x[0] for x in result)),
            "repeated requests in {!r}".format(result),
        )
        # no meminfo -> no adjustment
        self.assertNotIn(("3", unittest.mock.ANY), result)
        # pref_mem==maxmem==current, shouldn't adjust
        request = [x for x in result if x[0] == "2"][0]
        self.assertEqual(request[1], domains["2"].mem_actual)

        # bigger pref_mem -> bigger target
        request1 = [x for x in result if x[0] == "1"][0]  # mem_used 1GB
        request2 = [x for x in result if x[0] == "4"][0]  # mem_used 1.5GB
        self.assertGreater(request2[1], request1[1])

        # verify all requests exactly, when changing the algorithm this needs
        # to be re-validated manually
        self.assertEqual(
            result,
            [
                ("0", 3068708976),
                ("1", 2548378128),
                ("2", 4294967296),
                ("4", 3537898734),
                ("5", 1073741824),
            ],
        )

    def test_250_balance_when_low_on_mem(self):
        domains = {
            # below pref_mem
            "0": construct_dominfo(
                "0",
                mem_used=int(1024 * MB),
                mem_max=int(4096 * MB),
                mem_actual=int(768 * MB),
                mem_current=int(768 * MB),
            ),
            "1": construct_dominfo(
                "1",
                mem_used=int(1024 * MB),
                mem_max=int(4096 * MB),
                mem_actual=int(1536 * MB),
                mem_current=int(1536 * MB),
            ),
            # at maxmem
            "2": construct_dominfo(
                "2",
                mem_used=int(4096 * MB),
                mem_max=int(4096 * MB),
                mem_actual=int(4096 * MB),
                mem_current=int(4096 * MB),
            ),
            # no meminfo at all
            "3": construct_dominfo(
                "3",
                mem_used=None,
                mem_max=int(4096 * MB),
                mem_actual=int(4096 * MB),
                mem_current=int(4096 * MB),
            ),
            # at pref_mem, but can get more
            "4": construct_dominfo(
                "4",
                mem_used=int(1536 * MB),
                mem_max=int(4096 * MB),
                mem_actual=int(1536 * MB),
                mem_current=int(1536 * MB),
            ),
            # low maxmem
            "5": construct_dominfo(
                "5",
                mem_used=int(512 * MB),
                mem_max=int(1024 * MB),
                mem_actual=int(768 * MB),
                mem_current=int(768 * MB),
            ),
        }
        # call "balance" instead of "balance_when_low_on_mem" directly,
        # to collect donors/acceptors list
        result = qubes.qmemman.algo.balance(int(50 * MB), domains)
        # should be no repeats
        self.assertEqual(
            len(result),
            len(set(x[0] for x in result)),
            "repeated requests in {!r}".format(result),
        )
        # no meminfo -> no adjustment
        self.assertNotIn(("3", unittest.mock.ANY), result)
        for domid, target in result:
            if domains[domid].mem_used > domains[domid].mem_actual:
                # no domain should get less, if already below pref_mem
                self.assertGreaterEqual(
                    target,
                    domains[domid].mem_actual,
                    "Request for {} reduces in {!r}".format(domid, result),
                )
            else:
                # otherwise it _should_ get reduced
                self.assertLess(
                    target,
                    domains[domid].mem_actual,
                    "Request for {} increases in {!r}".format(domid, result),
                )

        # verify all requests exactly, when changing the algorithm this needs
        # to be re-validated manually
        self.assertEqual(
            result,
            [
                ("1", 1395864371),
                ("5", 697932185),
            ],
        )


class FakeXen:
    """Replacement for xen.lowlevel.xc.xc and xen.lowlevel.xs.xs.

    Domains reach a new memory target immediately.
    """

    def __init__(self, total_mem):
        self.total_mem = total_mem
        self.mem = {}
        self.mem_max = {}
        self.target_writes = []
        # domains that do not give memory back
        self.stuck = set()

    def add_domain(self, domid, mem, mem_max):
        self.mem[domid] = mem
        self.mem_max[domid] = mem_max

    # xen.lowlevel.xc.xc
    def physinfo(self):
        return {
            "total_memory": self.total_mem // 1024,
            "free_memory": (self.total_mem - sum(self.mem.values())) // 1024,
        }

    def domain_getinfo(self):
        return [
            {"domid": int(domid), "paused": False, "mem_kb": mem // 1024}
            for domid, mem in self.mem.items()
        ]

    def domain_setmaxmem(self, domid, maxmem_kb):
        pass

    def domain_set_target_mem(self, domid, target_kb):
        domid = str(domid)
        if domid not in self.stuck or target_kb * 1024 > self.mem[domid]:
            self.mem[domid] = target_kb * 1024

    # xen.lowlevel.xs.xs
    def read(self, _transaction, path):
        domid, key = path.split("/")[3], path.split("/")[-1]
        if key == "static-max" and domid in self.mem_max:
            return str(self.mem_max[domid] // 1024).encode()
        return None

    def write(self, _transaction, path, value):
        if path.endswith("/memory/target"):
            self.target_writes.append((path.split("/")[3], int(value)))


def converge(dom_dict, xen_free_mem):
    """Apply balance() requests as if all domains reached their targets.

    Return the new free memory (as passed to balance()).
    """
    for _ in range(10):
        for domid, target in qubes.qmemman.algo.balance(xen_free_mem, dom_dict):
            dom = dom_dict[domid]
            xen_free_mem -= target - dom.mem_actual
            dom.mem_actual = dom.mem_current = dom.last_target = target
    return xen_free_mem


class TC_10_Qmemman_significance(qubes.tests.QubesTestCase):
    def setUp(self):
        super().setUp()
        self.system_state = systemstate.SystemState()

    def is_significant(self, xen_free_mem):
        reqs = qubes.qmemman.algo.balance(
            xen_free_mem, self.system_state.dom_dict
        )
        return self.system_state.is_balance_req_significant(
            reqs, xen_free_mem + systemstate.XEN_FREE_MEM_LEFT
        ), sum(
            abs(target - self.system_state.dom_dict[domid].last_target)
            for domid, target in reqs
        )

    def add_domains(self, count, mem_used, mem_max, mem_actual):
        for domid in range(count):
            self.system_state.dom_dict[str(domid)] = construct_dominfo(
                str(domid),
                mem_used=mem_used + domid * 20 * MB,
                mem_max=mem_max,
                mem_actual=mem_actual,
                mem_current=mem_actual,
                last_target=mem_actual,
            )

    def test_000_rounding_margin_is_not_significant(self):
        # 128 GiB machine: balance() leaves 0.1% (~130 MiB) of the memory free
        self.add_domains(16, 5600 * MB, 64 * 1024 * MB, 1024 * MB)
        xen_free_mem = converge(
            self.system_state.dom_dict, 128 * 1024 * MB - 16 * 1024 * MB
        )
        self.assertGreater(xen_free_mem, 100 * MB)
        self.system_state.dom_dict["3"].mem_used += 30 * MB
        significant, transfer = self.is_significant(xen_free_mem)
        self.assertLess(transfer, systemstate.MIN_TOTAL_MEMORY_TRANSFER)
        self.assertFalse(significant)

    def test_001_unassignable_free_memory_is_not_significant(self):
        # every domain is at its maxmem, 2 GiB of Xen memory cannot be assigned
        self.add_domains(4, 1024 * MB, 4000 * MB, 4000 * MB)
        xen_free_mem = converge(self.system_state.dom_dict, 2048 * MB)
        self.system_state.dom_dict["2"].mem_used += 40 * MB
        significant, transfer = self.is_significant(xen_free_mem)
        self.assertEqual(transfer, 0)
        self.assertFalse(significant)

    def test_002_free_memory_to_assign_is_significant(self):
        self.add_domains(16, 5600 * MB, 64 * 1024 * MB, 1024 * MB)
        xen_free_mem = converge(
            self.system_state.dom_dict, 128 * 1024 * MB - 16 * 1024 * MB
        )
        significant, _ = self.is_significant(xen_free_mem + 120 * MB)
        self.assertTrue(significant)

    def test_003_big_transfer_is_significant(self):
        self.add_domains(16, 5600 * MB, 64 * 1024 * MB, 1024 * MB)
        xen_free_mem = converge(
            self.system_state.dom_dict, 128 * 1024 * MB - 16 * 1024 * MB
        )
        self.system_state.dom_dict["3"].mem_used += 100 * MB
        significant, transfer = self.is_significant(xen_free_mem)
        self.assertGreater(transfer, systemstate.MIN_TOTAL_MEMORY_TRANSFER)
        self.assertTrue(significant)


class TC_20_Qmemman_do_balance(qubes.tests.QubesTestCase):
    def setUp(self):
        super().setUp()
        self.now = 1000.0
        fake_time = unittest.mock.Mock()
        fake_time.monotonic.side_effect = lambda: self.now
        fake_time.sleep.side_effect = self.sleep
        patch = unittest.mock.patch.object(systemstate, "time", fake_time)
        patch.start()
        self.addCleanup(patch.stop)
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        self.avail_mem_file = os.path.join(tmpdir.name, "qmemman-avail-mem")
        patch = unittest.mock.patch.object(
            qubes.config, "qmemman_avail_mem_file", self.avail_mem_file
        )
        patch.start()
        self.addCleanup(patch.stop)

        self.xen = FakeXen(8192 * MB)
        self.system_state = systemstate.SystemState()
        self.system_state.xc = self.system_state.xs = self.xen
        self.system_state.all_phys_mem = 8192 * MB
        for domid, mem_used, mem_max in (
            ("0", 1024, 4096),
            ("1", 400, 4000),
            ("2", 600, 4000),
            ("3", 800, 4000),
        ):
            self.xen.add_domain(domid, 1024 * MB, mem_max * MB)
            self.system_state.add_domain(domid)
            self.system_state.dom_dict[domid].mem_used = mem_used * MB
        self.system_state.do_balance()
        self.now += 60
        self.xen.target_writes.clear()

    def sleep(self, seconds):
        self.now += seconds

    def request(self):
        """Return (significant, any domain below pref) for the current state"""
        self.system_state.refresh_mem_actual()
        xenfree = self.system_state.get_free_xen_mem()
        reqs = qubes.qmemman.algo.balance(
            xenfree - systemstate.XEN_FREE_MEM_LEFT,
            self.system_state.dom_dict,
        )
        below_pref = any(
            0 < dom.last_target < qubes.qmemman.algo.pref_mem(dom)
            for dom in self.system_state.dom_dict.values()
        )
        return (
            self.system_state.is_balance_req_significant(reqs, xenfree),
            below_pref,
        )

    def set_used(self, domid, mem_used):
        self.system_state.dom_dict[domid].mem_used = mem_used * MB

    def avail_mem(self):
        xenfree = self.system_state.get_free_xen_mem()
        return qubes.qmemman.algo.mem_info(
            xenfree - systemstate.XEN_FREE_MEM_LEFT, self.system_state.dom_dict
        )["total_available_mem"]

    def test_000_surplus_balance_rate_limited(self):
        # first change after a quiet period: balanced at once
        self.set_used("1", 500)
        self.assertEqual(self.request(), (True, False))
        self.system_state.do_balance()
        self.assertNotEqual(self.xen.target_writes, [])
        first_balance = self.now
        self.xen.target_writes.clear()

        # next change 1s later only moves surplus memory: postponed
        self.now += 1
        self.set_used("1", 400)
        self.assertEqual(self.request(), (True, False))
        self.system_state.do_balance()
        self.assertEqual(self.xen.target_writes, [])
        due = first_balance + systemstate.MIN_SURPLUS_BALANCE_INTERVAL_S
        self.assertEqual(self.system_state.deferred_balance_time, due)

        # later changes do not move the deadline
        self.now += 2
        self.set_used("2", 700)
        self.system_state.do_balance()
        self.assertEqual(self.xen.target_writes, [])
        self.assertEqual(self.system_state.deferred_balance_time, due)

        # deferred balance, as called by qmemmand's timer
        self.now = due
        self.system_state.deferred_balance_time = None
        self.system_state.do_balance()
        self.assertNotEqual(self.xen.target_writes, [])
        self.assertIsNone(self.system_state.deferred_balance_time)
        self.assertEqual(self.request(), (False, False))

    def test_001_balance_for_domain_below_pref_not_postponed(self):
        self.set_used("1", 500)
        self.system_state.do_balance()
        self.xen.target_writes.clear()
        self.now += 1
        # domain 2 now needs more than its current target
        self.set_used("2", 1400)
        self.assertEqual(self.request(), (True, True))
        self.system_state.do_balance()
        self.assertIn("2", [domid for domid, _ in self.xen.target_writes])
        self.assertEqual(self.request(), (False, False))

    def test_002_balance_when_low_on_memory_not_postponed(self):
        self.set_used("1", 500)
        self.system_state.do_balance()
        self.xen.target_writes.clear()
        self.now += 1
        # sum of pref_mem() above all memory: donors are squeezed to their
        # pref_mem() before acceptors get anything
        self.set_used("1", 3000)
        self.set_used("2", 1500)
        self.assertLessEqual(self.avail_mem(), 0)
        self.system_state.do_balance()
        self.assertNotEqual(self.xen.target_writes, [])

    def test_003_balance_with_low_xen_free_memory_not_postponed(self):
        self.set_used("1", 500)
        self.system_state.do_balance()
        self.xen.target_writes.clear()
        self.now += 1
        # memory taken by something else, e.g. a domain being created
        self.xen.mem["99"] = 300 * MB
        self.system_state.do_balance()
        self.assertNotEqual(self.xen.target_writes, [])

    def test_004_aborted_balance_continued_later(self):
        # domain 3 does not give memory back, so do_balance() stops waiting
        # for it and must schedule the rest of the balance
        self.xen.stuck.add("3")
        self.set_used("3", 400)
        self.set_used("1", 900)
        self.system_state.do_balance()
        due = self.system_state.deferred_balance_time
        self.assertEqual(
            due, self.now + systemstate.MIN_SURPLUS_BALANCE_INTERVAL_S
        )
        self.xen.target_writes.clear()
        self.now = due
        self.system_state.deferred_balance_time = None
        self.system_state.do_balance()
        self.assertIn("1", [domid for domid, _ in self.xen.target_writes])

    def test_010_avail_mem_updated_without_balance(self):
        self.set_used("3", 820)
        self.assertEqual(self.request(), (False, False))
        self.system_state.do_balance()
        self.assertEqual(self.xen.target_writes, [])
        with open(self.avail_mem_file, encoding="ascii") as file:
            self.assertEqual(int(file.read()), self.avail_mem())

    def test_011_avail_mem_updated_when_balance_postponed(self):
        self.set_used("1", 500)
        self.system_state.do_balance()
        self.xen.target_writes.clear()
        self.now += 1
        self.set_used("1", 300)
        self.system_state.do_balance()
        self.assertEqual(self.xen.target_writes, [])
        with open(self.avail_mem_file, encoding="ascii") as file:
            self.assertEqual(int(file.read()), self.avail_mem())


class TC_30_Qmemmand_deferred_balance(qubes.tests.QubesTestCase):
    def setUp(self):
        super().setUp()
        self.now = 1000.0
        self.system_state = unittest.mock.Mock(deferred_balance_time=None)
        self.timer_class = unittest.mock.Mock()
        fake_time = unittest.mock.Mock()
        fake_time.monotonic.side_effect = lambda: self.now
        for patch in (
            unittest.mock.patch.object(
                qmemmand, "system_state", self.system_state
            ),
            unittest.mock.patch.object(
                qmemmand.threading, "Timer", self.timer_class
            ),
            unittest.mock.patch.object(qmemmand, "time", fake_time),
            unittest.mock.patch.object(
                qmemmand, "deferred_balance_timer", None
            ),
            unittest.mock.patch.object(
                qmemmand, "force_refresh_domain_list", False
            ),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_000_timer_started_once(self):
        self.system_state.deferred_balance_time = self.now + 3
        with qmemmand.GLOBAL_LOCK:
            qmemmand.schedule_deferred_balance()
            qmemmand.schedule_deferred_balance()
        self.timer_class.assert_called_once_with(3.0, qmemmand.deferred_balance)
        self.timer_class.return_value.start.assert_called_once_with()

    def test_001_deferred_balance(self):
        self.system_state.deferred_balance_time = self.now
        qmemmand.deferred_balance()
        self.system_state.do_balance.assert_called_once_with()
        self.assertIsNone(self.system_state.deferred_balance_time)
        self.timer_class.assert_not_called()

    def test_002_deferred_balance_waits_for_domain_list_refresh(self):
        qmemmand.force_refresh_domain_list = True
        self.system_state.deferred_balance_time = self.now
        qmemmand.deferred_balance()
        self.system_state.do_balance.assert_not_called()
        interval = systemstate.MIN_SURPLUS_BALANCE_INTERVAL_S
        self.assertEqual(
            self.system_state.deferred_balance_time, self.now + interval
        )
        self.timer_class.assert_called_once_with(
            interval, qmemmand.deferred_balance
        )

    def test_010_meminfo_change_schedules_deferred_balance(self):
        watcher = qmemmand.XSWatcher.__new__(qmemmand.XSWatcher)
        watcher.log = unittest.mock.Mock()
        watcher.handle = unittest.mock.Mock()
        watcher.handle.read.return_value = b"409600"
        watcher.watch_token_dict = {"3": None}

        def refresh_meminfo(_domid, _meminfo):
            self.system_state.deferred_balance_time = self.now + 5

        self.system_state.refresh_meminfo.side_effect = refresh_meminfo
        watcher.meminfo_changed("3")
        self.system_state.refresh_meminfo.assert_called_once_with(
            "3", b"409600"
        )
        self.timer_class.assert_called_once_with(5.0, qmemmand.deferred_balance)
