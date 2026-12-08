# J: serve_requests() (handle_request loop) vs serve_forever(): wakeups while idle, and same request handling
# (sequential clients, garbage input, client that disconnects without sending, lock always released).
import importlib, logging, os, socket, socketserver, sys, tempfile, threading, time, types
sys.path.insert(0, os.environ["QTREE"]); logging.disable(logging.CRITICAL)
stubs = {m: types.ModuleType(m) for m in ("xen", "xen.lowlevel", "xen.lowlevel.xc", "xen.lowlevel.xs")}
stubs["xen"].lowlevel = stubs["xen.lowlevel"]; stubs["xen.lowlevel"].xc = stubs["xen.lowlevel.xc"]; stubs["xen.lowlevel"].xs = stubs["xen.lowlevel.xs"]
sys.modules.update(stubs)
qmemmand = importlib.import_module("qubes.tools.qmemmand")
class SS:
    calls = []
    def do_balloon(self, m): self.calls.append(("balloon", m)); return m < 10**9
    def do_balloon_dom(self, d): self.calls.append(("dom", d)); return True
qmemmand.system_state = SS()
def switches(t):
    return sum(int(l.split()[1]) for l in open("/proc/self/task/%d/status" % t.native_id) if "ctxt_switches" in l)
def talk(path, *msgs, close_first=False):
    out = []
    with socket.socket(socket.AF_UNIX) as c:
        c.settimeout(5); c.connect(path)
        for m in msgs:
            c.sendall(m); out.append(c.recv(64))
    return out
for kind in ("serve_forever", "serve_requests"):
    if kind == "serve_requests" and not hasattr(qmemmand, "serve_requests"):
        print("serve_requests: not in this tree"); continue
    d = tempfile.mkdtemp(dir="/dev/shm"); path = d + "/s"
    server = socketserver.UnixStreamServer(path, qmemmand.QMemmanReqHandler)
    target = server.serve_forever if kind == "serve_forever" else (lambda: qmemmand.serve_requests(server))
    t = threading.Thread(target=target, daemon=True); t.start(); time.sleep(0.3)
    b = switches(t); time.sleep(5); idle = switches(t) - b
    qmemmand.force_refresh_domain_list = False
    r = [talk(path, b"1000"), talk(path, b"2000000000"), talk(path, b"3:0 4:500"), talk(path, b"\xff\xfe"), talk(path), talk(path, b"bogus"),
         talk(path, b"1000", b"2000"), talk(path, b"5000")]
    time.sleep(0.3)
    print("%-15s idle wakeups in 5 s: %2d | responses %s | lock free afterwards: %s | thread alive: %s | flag %s" % (
        kind, idle, [x[0][:-1].decode() if x and x[0] else x for x in r], not qmemmand.GLOBAL_LOCK.locked(), t.is_alive(), qmemmand.force_refresh_domain_list))
