import sys, os, importlib.machinery, importlib.util
tree, base = sys.argv[1], sys.argv[2]
sys.path.insert(0, tree)
loader = importlib.machinery.SourceFileLoader("qsa", tree + "/app-menu/qubes-session-autostart")
spec = importlib.util.spec_from_loader("qsa", loader); qsa = importlib.util.module_from_spec(spec); loader.exec_module(qsa)
from qubesagent.xdg import find_dropins, load_desktop_entry_with_dropins
dropdir = tree + "/_root/etc/qubes/autostart"
dropins = find_dropins(base, dropdir)
print("  dropins:", [d.replace(tree + "/_root", "") for d in dropins])
entry = load_desktop_entry_with_dropins(base, dropins)
real = os.path.exists
for cups in (False, True):
    os.path.exists = lambda p, cups=cups: cups if p == "/run/qubes-service/cups" else real(p)
    print("  cups service %s -> applet started: %s" % ("on " if cups else "off", qsa.entry_should_be_started(entry, ["QUBES", "X-QUBES", "X-AppVM"])))
os.path.exists = real
