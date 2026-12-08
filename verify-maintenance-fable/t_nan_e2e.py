#!/usr/bin/python3
"""End-to-end (dom0-side code only): untrusted stderr bytes of one qube ->
real QubeConnection._collect_stderr -> real status queue -> real
MultipleUpdateMultipleProgressBar.feeding() with SimpleTerminalBar
(what `qubes-vm-update --just-print-progress`, i.e. the updater GUI, runs).
Usage: t_nan_e2e.py <payload-line>"""
import io, sys, logging, types, contextlib, traceback
from vmupdate import update_manager as um
from vmupdate.qube_connection import QubeConnection
from vmupdate.agent.source.status import StatusInfo, FinalStatus

class Q:
    def __init__(self, name): self.name = name

payload = sys.argv[1].encode() + b"\n"
um.SimpleTerminalBar.reinit_class(False)
bar = um.MultipleUpdateMultipleProgressBar(
    dummy=False, output=um.SimpleTerminalBar, max_concurrency=1, printer=None)
for n in ("evil", "good"):
    bar.add_bar(n)
bar.pool.close()

# the "good" qube is half-way; the "evil" qube sends the payload as a progress line
bar.status_notifier.put(StatusInfo.updating(Q("good"), 50.0))
conn = QubeConnection(Q("evil"), None, False, logging.getLogger("t"), True,
                      bar.status_notifier)
proc = types.SimpleNamespace(stderr=io.BytesIO(b"12.5\n" + payload))
conn._collect_stderr(proc)
bar.status_notifier.put(StatusInfo.updating(Q("good"), 100.0))
bar.status_notifier.put(StatusInfo.done(Q("good"), FinalStatus.SUCCESS))
bar.status_notifier.put(StatusInfo.done(Q("evil"), FinalStatus.ERROR))

err = io.StringIO()
try:
    with contextlib.redirect_stderr(err):
        bar.feeding()
    res = "feeding() completed"
except Exception as e:
    res = "feeding() CRASHED: %s: %s" % (type(e).__name__, e)
lines = [l for l in err.getvalue().splitlines() if l]
print(repr(sys.argv[1]), "->", res, "| lines:", len(lines), "| last good line:",
      ([l for l in lines if l.startswith("good ")] or ["<none>"])[-1])
bar.pool.terminate(); bar.manager.shutdown()
