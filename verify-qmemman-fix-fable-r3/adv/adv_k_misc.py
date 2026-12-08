# K: (1) series commit 2 - is the FIRST mem_set() of a new domain ever skipped (Xen maxmem then stays what libxl set)?
#    (2) side check, existing upstream behaviour: a very large meminfo number
from r2common import *
name = os.path.basename(TREE)
class Xen2(FakeXen):
    setmax = []
    def domain_setmaxmem(self, domid, kb): self.setmax.append((str(domid), kb))
    def read(self, _t, path):
        domid, key = path.split("/")[3], path.split("/")[-1]
        if key == "target" and domid in self.mem: return str(self.mem[domid] // 1024).encode()
        return FakeXen.read(self, _t, path)
w = World(16384); w.xen.__class__ = Xen2
for d, mem, mx in (("0", 4096, 4096), ("1", 1000, 8000), ("2", 1000, 8000), ("7", 1000, 1000)): w.xen.add_domain(d, mem * MB, mx * MB)
w.domlist()
for d, u in (("0", 1500), ("1", 600), ("2", 600)): w.meminfo(d, u)
w.run_timers(w.now + 30); Xen2.setmax.clear()
# qube 7: memory == maxmem == 1000 MiB, but it reports meminfo; its computed target is its maxmem == its initial target
w.meminfo("7", 900); w.meminfo("1", 1500); w.run_timers(w.now + 30)
print("[%s] K1 applied balances %d; domain_setmaxmem calls for the new qube 7: %d (others: %d)" % (
    name, w.applied, sum(1 for d, _ in Xen2.setmax if d == "7"), sum(1 for d, _ in Xen2.setmax if d != "7")))

w = World(16384)
for d, mx in (("0", 4096), ("1", 8000), ("2", 8000), ("9", 1000)): w.xen.add_domain(d, 1000 * MB, mx * MB)
w.domlist()
for d, u in (("0", 1500), ("1", 600), ("2", 600), ("9", 500)): w.meminfo(d, u)
w.run_timers(w.now + 30); w.xen.target_writes.clear()
w.meminfo_raw("9", b"9" * 400)
try:
    w.ss.do_balance(); r = "no exception"
except Exception as e: r = "do_balance() raises %s: %s" % (type(e).__name__, e)
w.meminfo("1", 3000); w.run_timers(w.now + 30)
resp = w.request(str(12000 * MB).encode())
print("[%s] K2 after qube 9 wrote a 400-digit meminfo: %s | target writes after qube 1 then grew 600 -> 3000 MiB: %d | request_mem(12 GiB) response: %r | lock free: %s" % (
    name, r, len(w.xen.target_writes), resp, not qmemmand.GLOBAL_LOCK.locked()))
w.meminfo("9", 500); w.meminfo("1", 3001)
print("[%s] K2 after qube 9 wrote a normal value again: target writes %d" % (name, len(w.xen.target_writes)))
