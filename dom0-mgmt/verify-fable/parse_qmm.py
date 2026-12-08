# verify-fable: parse an upstream qmemman debug log (QubesOS/qubes-issues#11121, qmemman2.log)
import re, sys, ast, collections, datetime
MiB = 1 << 20
LEFT = 50 * MiB
last = {}            # domid -> last_target (from mem-set / stat lines)
used = {}            # domid -> meminfo KiB
ev = []              # per balance records
cur = None
t0 = t1 = None
memsets = noop_sets = 0
for line in open(sys.argv[1], errors="replace"):
    m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) (\S+)\[\d+\]: (.*)", line)
    if not m:
        continue
    ts = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp() + int(m.group(2)) / 1000
    t0 = t0 or ts; t1 = ts
    msg = m.group(4)
    mm = re.match(r"refresh_meminfo\(domid=(\d+), untrusted_meminfo_key=b\x27(\d+)\x27\)", msg)
    if mm:
        d = mm.group(1); new = int(mm.group(2))
        cur = dict(ts=ts, trig=d, dused=(new - used[d]) if d in used else None)
        used[d] = new
        continue
    mm = re.match(r"is_balance_req_significant\(memset_reqs=(\[.*\]), xenfree=(-?\d+)\)", msg)
    if mm and cur is not None:
        cur["reqs"] = ast.literal_eval(mm.group(1)); cur["xenfree"] = int(mm.group(2))
        continue
    mm = re.match(r"stat: dom \x27(\d+)\x27 act=(\d+) pref=(\d+) last_target=(\d+)", msg)
    if mm:
        last[mm.group(1)] = int(mm.group(4))
        if cur is not None:
            cur.setdefault("stat", {})[mm.group(1)] = (int(mm.group(2)), int(mm.group(3)), int(mm.group(4)))
        continue
    mm = re.match(r"is_balance_req_significant return (True|False)", msg)
    if mm and cur is not None and "reqs" in cur:
        cur["sig"] = mm.group(1) == "True"
        ev.append(cur)
        if not cur["sig"]:
            cur = None
        continue
    mm = re.match(r"mem-set domain (\d+) to (\d+)", msg)
    if mm:
        d, v = mm.group(1), int(mm.group(2))
        memsets += 1
        if cur is not None:
            cur.setdefault("sets", []).append((d, v, last.get(d)))
        if last.get(d) == v:
            noop_sets += 1
        last[d] = v
print("span %.1f s; balances with meminfo trigger: %d (significant %d)" % (t1 - t0, len(ev), sum(e["sig"] for e in ev)))
print("mem-set calls: %d, of which target == previous target: %d (%.0f%%)" % (memsets, noop_sets, 100.0 * noop_sets / max(1, memsets)))
skip = float(sys.argv[2]) if len(sys.argv) > 2 else 5.0
E = [e for e in ev if e["ts"] - t0 > skip]
S = [e for e in E if e["sig"]]
print("after first %.0f s (daemon start-up excluded): %d balances, %d significant, %.2f/s" % (skip, len(E), len(S), len(S) / (t1 - t0 - skip)))
trig = collections.Counter(e["trig"] for e in E)
print("meminfo writers (domid: count):", dict(trig.most_common(12)))
du = [abs(e["dused"]) / 1024 for e in E if e["dused"] is not None]
du.sort()
print("abs(d used) per meminfo update MiB: median %.0f p90 %.0f max %.0f" % (du[len(du) // 2], du[int(len(du) * .9)], du[-1]))
tot_tr = []; xterm = []; nset = nnoop = 0; gross = 0; only_x = 0; ndom = []
for e in S:
    st = e.get("stat", {})
    tr = sum(abs(v - st[d][2]) for d, v in e["reqs"] if d in st)
    tot_tr.append(tr / MiB); xterm.append(abs(e["xenfree"] - LEFT) / MiB)
    if tr <= 150 * MiB:
        only_x += 1
    ndom.append(len(e["reqs"]))
    for d, v, prev in e.get("sets", []):
        nset += 1; gross += abs(v - prev) if prev is not None else 0
        if prev == v:
            nnoop += 1
def q(a, p):
    a = sorted(a); return a[min(len(a) - 1, int(len(a) * p))]
print("significant balances: domains per request median %d; total_mem_transfer MiB median %.0f p10 %.0f p90 %.0f; abs(xenfree-50MiB) MiB median %.0f p10 %.0f p90 %.0f" % (
    q(ndom, .5), q(tot_tr, .5), q(tot_tr, .1), q(tot_tr, .9), q(xterm, .5), q(xterm, .1), q(xterm, .9)))
print("significant ONLY because of the xenfree term (total_mem_transfer alone <= 150 MiB): %d of %d" % (only_x, len(S)))
print("mem-sets in these balances: %d, unchanged target: %d (%.0f%%), gross target movement %.0f MiB (%.0f MiB/s)" % (
    nset, nnoop, 100.0 * nnoop / max(1, nset), gross / MiB, gross / MiB / (t1 - t0 - skip)))
# T and P at the last significant balance
e = S[-1]; st = e["stat"]
T = e["xenfree"] - LEFT + sum(a for a, p, l in st.values()); P = sum(p for a, p, l in st.values())
capped = sum(1 for d, v in e["reqs"] if v in (4194304000, 4294967296))
print("last significant balance: %d domains with meminfo, T=%.1f GiB P=%.1f GiB T/P=%.2f, requests at 4000/4096 MiB cap: %d of %d, xenfree=%.0f MiB" % (
    len(st), T / 2**30, P / 2**30, T / P, capped, len(e["reqs"]), e["xenfree"] / MiB))
