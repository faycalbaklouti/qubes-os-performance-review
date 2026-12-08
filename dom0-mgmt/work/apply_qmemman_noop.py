import sys

p = sys.argv[1]
s = open(p).read()
old = """            if dom.paused:
                continue
            self.mem_set(domid, mem)
"""
new = """            if dom.paused:
                continue
            if mem == dom.last_target:
                # Unchanged target: re-sending it would only wake the qube's
                # balloon driver (and other xenstore watchers) for nothing.
                continue
            self.mem_set(domid, mem)
"""
assert s.count(old) == 1, s.count(old)
open(p, "w").write(s.replace(old, new))
print("patched", p)
