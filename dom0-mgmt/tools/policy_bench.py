#!/usr/bin/python3
# pb-dom0mgmt: read-only microbenchmark of the per-qrexec-call policy path:
#  (a) internal.GetSystemInfo round trip + JSON parse (done once per qrexec call by qrexec-policy-daemon)
#  (b) policy.evaluate() with the cached FilePolicy
#  (c) FilePolicy parse (cost of a reload after a policy file change)
# No daemon is contacted except qubesd's internal socket (read-only call).
import time, json, sys, statistics
from qrexec import utils
from qrexec.policy import parser
from qrexec.tools.qrexec_policy_exec import prepare_resolution_types

N = int(sys.argv[1]) if len(sys.argv) > 1 else 50


def bench(fn, n=N):
    ts = []
    for _ in range(n):
        t = time.perf_counter()
        r = fn()
        ts.append((time.perf_counter() - t) * 1000)
    return statistics.median(ts), r


raw_t, raw = bench(lambda: utils.qubesd_call('dom0', 'internal.GetSystemInfo'))
parse_t, _ = bench(lambda: json.loads(raw.decode()))
full_t, si = bench(utils.get_system_info)
pol_t, policy = bench(lambda: parser.FilePolicy(policy_path=[__import__('qrexec').RUNTIME_POLICY_PATH, __import__('qrexec').POLICYPATH]), 5)
n_rules = sum(1 for _ in policy.rules)


def ev(service, arg, src, dst):
    req = parser.Request(service, arg, src, dst, system_info=si,
                         **prepare_resolution_types(just_evaluate=True, assume_yes_for_ask=True,
                                                    allow_resolution_type=None))
    try:
        return type(policy.evaluate(req)).__name__
    except Exception as e:
        return type(e).__name__


ev_t1, r1 = bench(lambda: ev('qubes.GetDate', '+', 'sys-firewall', '@default'))
ev_t2, r2 = bench(lambda: ev('qubes.Filecopy', '+', 'sys-firewall', 'sys-net'))
ev_t3, r3 = bench(lambda: ev('admin.vm.List', '+', 'sys-firewall', 'dom0'))
print('domains=%d GetSystemInfo: raw call %.2f ms (%d B), json parse %.2f ms, get_system_info total %.2f ms' % (
    len(si['domains']), raw_t, len(raw), parse_t, full_t))
print('policy reload (FilePolicy parse) %.1f ms, rules=%d' % (pol_t, n_rules))
print('evaluate: GetDate %.3f ms (%s); Filecopy %.3f ms (%s); admin.vm.List %.3f ms (%s)' % (ev_t1, r1, ev_t2, r2, ev_t3, r3))
