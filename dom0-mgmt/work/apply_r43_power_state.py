import sys

p = sys.argv[1]
s = open(p).read()
old = """            if libvirt_domain.isActive():
                # pylint: disable=line-too-long
                if libvirt_domain.state()[0] == libvirt.VIR_DOMAIN_PAUSED:
                    return "Paused"
                if libvirt_domain.state()[0] == libvirt.VIR_DOMAIN_CRASHED:
                    return "Crashed"
                if libvirt_domain.state()[0] == libvirt.VIR_DOMAIN_SHUTDOWN:
                    return "Halting"
                if libvirt_domain.state()[0] == libvirt.VIR_DOMAIN_SHUTOFF:
                    return "Dying"
                if (
                    libvirt_domain.state()[0] == libvirt.VIR_DOMAIN_PMSUSPENDED
                ):  # nopep8
                    return "Suspended"
"""
new = """            if libvirt_domain.isActive():
                # one libvirt round trip, not one per comparison
                state = libvirt_domain.state()[0]
                if state == libvirt.VIR_DOMAIN_PAUSED:
                    return "Paused"
                if state == libvirt.VIR_DOMAIN_CRASHED:
                    return "Crashed"
                if state == libvirt.VIR_DOMAIN_SHUTDOWN:
                    return "Halting"
                if state == libvirt.VIR_DOMAIN_SHUTOFF:
                    return "Dying"
                if state == libvirt.VIR_DOMAIN_PMSUSPENDED:
                    return "Suspended"
"""
assert s.count(old) == 1
open(p, "w").write(s.replace(old, new))
print("patched", p)
