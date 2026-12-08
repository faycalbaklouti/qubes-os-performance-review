import sys
sys.path.insert(0, "/srv/qubes-lab/runs/perf-broad-20261208/src/qubes-core-admin")
sys.path.insert(0, sys.argv[1])
import qubes, qubes.ext, qubes.vm
import qubesappmenusext
ext = qubesappmenusext.AppmenusExtension()
import qubes.vm.qubesvm
for holder in (qubes.vm.LocalVM,):
  for ev in ("property-set:provides_network", "property-set:guivm", "property-set:label", "domain-init", "property-set:auto_cleanup", "property-reset:auto_cleanup", "domain-feature-set:internal"):
    hs = [getattr(h, "__name__", repr(h)) for h in holder.__handlers__.get(ev, []) if "ppmenus" in repr(h)]
    if hs or True: print(holder.__name__, ev, "->", hs)
