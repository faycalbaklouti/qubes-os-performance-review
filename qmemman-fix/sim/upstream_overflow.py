# One-off check on an unmodified tree: does each of balance() and balloon()
# raise when one domain reports a 400-digit meminfo value?
import sys
sys.path.insert(0, sys.argv[1])
import qubes.qmemman.algo as algo
from qubes.qmemman.domainstate import DomainState

MB = 1024 * 1024


def domains():
    dom0, dom1 = DomainState("0"), DomainState("1")
    for dom, actual in ((dom0, 1736), (dom1, 1536)):
        dom.mem_max, dom.mem_actual, dom.mem_current = 4096 * MB, actual * MB, actual * MB
    dom0.mem_used = 1024 * MB
    algo.refresh_meminfo_for_domain(dom1, b"9" * 400)
    return {"0": dom0, "1": dom1}


for name, call in (("balance", lambda d: algo.balance(1024 * MB, d)),
                   ("balloon", lambda d: algo.balloon(512 * MB, d))):
    try:
        call(domains())
        print("%s: no exception" % name)
    except Exception as e:  # pylint: disable=broad-except
        print("%s: %s: %s" % (name, type(e).__name__, e))
