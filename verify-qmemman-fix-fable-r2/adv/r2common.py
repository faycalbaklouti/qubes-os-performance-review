# verify-qmemman-fix-fable-r2: harness around the REAL modules of the tree in $QTREE
# (real SystemState, real XSWatcher / QMemmanReqHandler / timer functions; fake Xen, fake clock, manual timers).
# Works on the unpatched tree too (no timer there).
import importlib, logging, os, sys, tempfile, types
TREE = os.environ["QTREE"]
sys.path.insert(0, TREE)
logging.disable(logging.CRITICAL)
stubs = {m: types.ModuleType(m) for m in ("xen", "xen.lowlevel", "xen.lowlevel.xc", "xen.lowlevel.xs")}
stubs["xen"].lowlevel = stubs["xen.lowlevel"]; stubs["xen.lowlevel"].xc = stubs["xen.lowlevel.xc"]; stubs["xen.lowlevel"].xs = stubs["xen.lowlevel.xs"]
sys.modules.update(stubs)
import qubes.config
import qubes.qmemman.algo as algo
systemstate = importlib.import_module("qubes.qmemman.systemstate")
qmemmand = importlib.import_module("qubes.tools.qmemmand")
MB = 1024 * 1024
PATCHED = hasattr(qmemmand, "schedule_deferred_balance")
tmp = tempfile.mkdtemp(prefix="qmmadv2-", dir="/dev/shm")
qubes.config.qmemman_avail_mem_file = os.path.join(tmp, "avail")


class FakeXen:
    """xc + xs of SystemState. lag=False: domains reach a target at once; lag=True: only when settle() is called."""
    def __init__(self, total, lag=False):
        self.total, self.lag = total, lag
        self.mem, self.mem_max, self.target, self.dying = {}, {}, {}, set()
        self.xs_known = set()          # domids with /local/domain/<id>/domid
        self.target_writes = []
        self.getinfo_error = None
    def add_domain(self, domid, mem, mem_max, xs=True):
        self.mem[domid] = mem; self.mem_max[domid] = mem_max
        if xs: self.xs_known.add(domid)
    def del_domain(self, domid):
        self.mem.pop(domid, None); self.xs_known.discard(domid); self.target.pop(domid, None)
    def settle(self, frac=1.0):
        for d, t in self.target.items():
            if d in self.mem: self.mem[d] += int((t - self.mem[d]) * frac)
    def physinfo(self):
        return {"total_memory": self.total // 1024, "free_memory": (self.total - sum(self.mem.values())) // 1024}
    def domain_getinfo(self):
        if self.getinfo_error: raise self.getinfo_error
        return [{"domid": int(d), "paused": False, "dying": d in self.dying, "mem_kb": m // 1024} for d, m in self.mem.items()]
    def domain_setmaxmem(self, domid, kb): pass
    def domain_set_target_mem(self, domid, kb):
        self.target[str(domid)] = kb * 1024
        if not self.lag: self.mem[str(domid)] = kb * 1024
    def read(self, _t, path):
        domid, key = path.split("/")[3], path.split("/")[-1]
        if key == "static-max" and domid in self.mem_max: return str(self.mem_max[domid] // 1024).encode()
        return None
    def write(self, _t, path, value):
        if path.endswith("/memory/target"): self.target_writes.append((path.split("/")[3], int(value)))


class WatchHandle:
    def __init__(self, xen): self.xen, self.meminfo = xen, {}
    def ls(self, _t, path): return sorted(self.xen.xs_known)
    def read(self, _t, path):
        domid, key = path.split("/")[3], path.split("/")[-1]
        if domid not in self.xen.xs_known: return None
        if key == "domid": return domid.encode()
        if key == "meminfo": return self.meminfo.get(domid)
        return None
    def watch(self, path, token): pass
    def unwatch(self, path, token): pass


class Request:
    def __init__(self, *reqs): self.requests, self.responses = list(reqs), []
    def recv(self, _n): return self.requests.pop(0) if self.requests else b""
    def send(self, data): self.responses.append(data)


class World:
    def __init__(self, total_mb, lag=False):
        w = self
        self.now, self.timers, self.timer_runs, self.applied, self.memsets, self.gross = 1000.0, [], 0, 0, 0, 0
        class Timer:
            def __init__(self, interval, function): self.due, self.function, self.daemon = w.now + interval, function, False
            def start(self): w.timers.append(self)
        self.Timer = Timer
        ft = types.SimpleNamespace(monotonic=lambda: w.now, sleep=self.sleep, time=lambda: w.now)
        systemstate.time = ft
        if PATCHED:
            qmemmand.time = ft
            qmemmand.threading = types.SimpleNamespace(Timer=Timer, Lock=__import__("threading").Lock)
            qmemmand.deferred_balance_timer = None
        qmemmand.force_refresh_domain_list = False
        self.xen = FakeXen(total_mb * MB, lag)
        self.ss = systemstate.SystemState()
        self.ss.xc = self.ss.xs = self.xen
        self.ss.all_phys_mem = total_mb * MB
        qmemmand.system_state = self.ss
        real_mem_set, real_do_balance = self.ss.mem_set, self.ss.do_balance
        def mem_set(domid, val):
            w.memsets += 1; w.gross += abs(val - w.ss.dom_dict[domid].last_target); real_mem_set(domid, val)
        def do_balance():
            before = w.memsets; real_do_balance()
            if w.memsets != before: w.applied += 1
        self.ss.mem_set, self.ss.do_balance = mem_set, do_balance
        self.watcher = qmemmand.XSWatcher.__new__(qmemmand.XSWatcher)
        self.watcher.log = logging.getLogger("x")
        self.watcher.handle = WatchHandle(self.xen)
        self.watcher.watch_token_dict = {}
    def sleep(self, s): self.now += s
    def domlist(self): self.watcher.domain_list_changed()
    def meminfo(self, domid, used_mb):
        self.watcher.handle.meminfo[domid] = str(int(used_mb * 1024)).encode()
        self.watcher.meminfo_changed(domid)
    def meminfo_raw(self, domid, raw):
        self.watcher.handle.meminfo[domid] = raw
        self.watcher.meminfo_changed(domid)
    def request(self, *reqs):
        h = qmemmand.QMemmanReqHandler.__new__(qmemmand.QMemmanReqHandler)
        h.request = Request(*reqs); h.handle(); return h.request.responses
    def run_timers(self, until):
        while self.timers and min(t.due for t in self.timers) <= until:
            t = min(self.timers, key=lambda t: t.due); self.timers.remove(t)
            self.now = max(self.now, t.due); self.timer_runs += 1; t.function()
        self.now = max(self.now, until)
    def xen_free_mb(self): return self.xen.physinfo()["free_memory"] // 1024
    def flag(self): return qmemmand.force_refresh_domain_list
