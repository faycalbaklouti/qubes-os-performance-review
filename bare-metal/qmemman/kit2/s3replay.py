#!/usr/bin/env python3
"""perf2bm scenario 3: replay one logged low-memory decision through the installed algo.py and both versions'
significance checks. The domains' act and pref come from the journal's "stat:" lines of the balance before it plus
the targets it set; the qube that reported in between gets the pref the low-memory line logged.
Usage: s3replay.py INSTALLED_QUBES_DIR PATCHED_QUBES_DIR RUNDIR REPEAT_START_MONO BEFORE_S LOW_S
"""
import ast
import re
import sys
import types

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
SRE = re.compile(r"^stat: dom '(\d+)' act=(\d+) pref=(\d+) last_target=(\d+)")
LRE = re.compile(r"^balance_when_low_on_mem\(xen_free_mem=(\d+), total_mem_pref_acceptors=(\d+), donors=(\[.*?\]), acceptors=(\[.*?\])\)")


def load_function(path, cls, name, glb):
    tree = ast.parse(open(path).read())
    node = next(n for c in tree.body if isinstance(c, ast.ClassDef) and c.name == cls
                for n in c.body if isinstance(n, ast.FunctionDef) and n.name == name)
    mod = ast.Module(body=[node], type_ignores=[])
    exec(compile(mod, path, "exec"), glb)
    return glb[name]


def main():
    inst, pat, run, a, before, low = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6])
    sys.path.insert(0, inst.rsplit("/qubes", 1)[0])
    import qubes.qmemman.algo as algo
    journal = [(float(m[1]), m[5]) for m in map(JRE.match, open(run + "/journal-unit.txt", errors="replace")) if m]
    doms = {}
    for t, m in journal:
        if abs(t - (a + before)) < 0.03:
            s = SRE.match(m)
            if s:
                doms[s[1]] = types.SimpleNamespace(mem_actual=int(s[2]), pref=int(s[3]), last_target=int(s[4]),
                                                   mem_max=4194304000, mem_used=1, no_progress=False, paused=False)
            r = re.match(r"^mem-set domain (\d+) to (\d+)$", m)
            if r and r[1] in doms:
                doms[r[1]].mem_actual = doms[r[1]].last_target = int(r[2])
    line = next(m for t, m in journal if abs(t - (a + low)) < 0.03 and m.startswith("balance_when_low_on_mem"))
    xen_free, pref_acc, donors, acceptors = LRE.match(line).groups()
    donors, acceptors = ast.literal_eval(donors), ast.literal_eval(acceptors)
    for d in acceptors:
        doms[d].pref = int(pref_acc) if len(acceptors) == 1 else doms[d].pref
    algo.pref_mem = lambda dom: dom.pref
    reqs = algo.balance_when_low_on_mem(doms, int(xen_free), int(pref_acc), donors, acceptors)
    xenfree = int(xen_free) + 50 * 1024 * 1024
    print("request:", [(d, m - doms[d].last_target) for d, m in reqs], "(change in bytes against last_target)")
    for label, path, names in (("stock", inst, ["is_balance_req_significant"]),
                               ("patched", pat, ["is_balance_req_urgent", "is_balance_req_significant"])):
        glb = {"qubes": types.SimpleNamespace(qmemman=types.SimpleNamespace(algo=algo))}
        src = open(path + "/qmemman/systemstate.py").read()
        for const in ("XEN_FREE_MEM_LEFT", "MIN_MEM_CHANGE_WHEN_UNDER_PREF", "MIN_TOTAL_MEMORY_TRANSFER"):
            glb[const] = eval(re.search(r"^%s = (.*)$" % const, src, re.M)[1])
        fns = {n: load_function(path + "/qmemman/systemstate.py", "SystemState", n, glb) for n in names}
        state = types.SimpleNamespace(dom_dict=doms, log=types.SimpleNamespace(debug=lambda *x: None, info=lambda *x: None))
        state.is_balance_req_urgent = lambda r, x: fns["is_balance_req_urgent"](state, r, x)
        print("%s: significant=%s%s" % (label, fns["is_balance_req_significant"](state, reqs, xenfree),
                                         "" if label == "stock" else ", urgent=%s" % fns["is_balance_req_urgent"](state, reqs, xenfree)))


main()
