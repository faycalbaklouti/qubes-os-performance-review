import sys

p = sys.argv[1]
s = open(p).read()
old = """            hotplug_max = self.xs.read(
                "", self.get_xs_path(domid, "hotplug-max")
            )
            static_max = self.xs.read("", self.get_xs_path(domid, "static-max"))
            if hotplug_max:
                dom.mem_max = int(hotplug_max) * 1024
                dom.use_hotplug = True
            elif static_max:
                dom.mem_max = int(static_max) * 1024
                dom.use_hotplug = False
            else:
"""
new = """            hotplug_max = self.xs.read(
                "", self.get_xs_path(domid, "hotplug-max")
            )
            # static-max only matters without hotplug-max; skip the extra
            # xenstore round trip otherwise
            static_max = (
                None
                if hotplug_max
                else self.xs.read("", self.get_xs_path(domid, "static-max"))
            )
            if hotplug_max:
                dom.mem_max = int(hotplug_max) * 1024
                dom.use_hotplug = True
            elif static_max:
                dom.mem_max = int(static_max) * 1024
                dom.use_hotplug = False
            else:
"""
assert s.count(old) == 1, s.count(old)
open(p, "w").write(s.replace(old, new))
print("patched", p)
