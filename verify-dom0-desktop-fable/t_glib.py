# Does a GLib timeout whose Python callback raises keep firing? (PyGObject in lab dom0)
import gi
from gi.repository import GLib
n = [0]
def cb():
    n[0] += 1
    raise RuntimeError("simulated QubesDaemonCommunicationError in refresh_icon")
GLib.timeout_add(100, cb)
loop = GLib.MainLoop()
GLib.timeout_add(1500, loop.quit)
loop.run()
print("pygobject", gi.__version__, "callback invocations in 1.5 s at 100 ms interval:", n[0])
