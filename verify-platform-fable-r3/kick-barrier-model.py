#!/usr/bin/env python3
"""Exhaustive store-buffer model of the blkback kick (verifier fable-r3, model tier only).

Kicker:  W(param)=1 ; [smp_mb] ; W(kicked)=1          (xen_blkif_ring_kick)
Thread:  W(kicked)=0 ; [smp_mb] ; r = R(param)        (xen_blkif_schedule, handling an earlier kick)
"Lost kick" = final kicked == 0 and the thread read the old param (r == 0).

Two machine models:
  TSO: one FIFO store buffer per CPU (x86).
  PSO: one FIFO store buffer per CPU and variable, so stores to different
       variables may reach memory out of order (a stand-in for weakly ordered
       CPUs such as arm64; it is NOT the arm64 model, only "stores may reorder").
smp_mb = the CPU cannot go on until its own store buffer is empty.
"""
import sys
from itertools import product

def run(model, mb_kicker, mb_thread):
    progs = [
        [("W", "param", 1)] + ([("MB",)] if mb_kicker else []) + [("W", "kicked", 1)],
        [("W", "kicked", 0)] + ([("MB",)] if mb_thread else []) + [("R", "param")],
    ]
    init = ((0, 0), ((), ()), (("param", 0), ("kicked", 1)), None)   # pcs, buffers, memory, r
    seen, stack, lost = set(), [init], False
    while stack:
        st = stack.pop()
        if st in seen:
            continue
        seen.add(st)
        pcs, bufs, mem, r = st
        memd = dict(mem)
        done = True
        for cpu in (0, 1):
            buf = bufs[cpu]
            # flush steps
            if buf:
                done = False
                if model == "TSO":
                    idxs = [0]
                else:  # PSO: oldest entry of each variable
                    idxs, vars_seen = [], set()
                    for i, (v, _) in enumerate(buf):
                        if v not in vars_seen:
                            vars_seen.add(v)
                            idxs.append(i)
                for i in idxs:
                    v, val = buf[i]
                    m2 = dict(memd); m2[v] = val
                    b2 = list(bufs); b2[cpu] = buf[:i] + buf[i+1:]
                    stack.append((pcs, tuple(b2), tuple(sorted(m2.items(), reverse=True)), r))
            if pcs[cpu] < len(progs[cpu]):
                done = False
                op = progs[cpu][pcs[cpu]]
                p2 = list(pcs); p2[cpu] += 1
                if op[0] == "W":
                    b2 = list(bufs); b2[cpu] = buf + ((op[1], op[2]),)
                    stack.append((tuple(p2), tuple(b2), mem, r))
                elif op[0] == "MB":
                    if not buf:
                        stack.append((tuple(p2), bufs, mem, r))
                else:
                    val = memd[op[1]]
                    for v, x in buf:
                        if v == op[1]:
                            val = x
                    stack.append((tuple(p2), bufs, mem, val))
        if done and memd["kicked"] == 0 and r == 0:
            lost = True
    return lost, len(seen)

for model, mk, mt in product(("TSO", "PSO"), (False, True), (False, True)):
    lost, n = run(model, mk, mt)
    verdict = "POSSIBLE" if lost else "impossible"
    print(f"{model}: mb in kicker={int(mk)} mb in thread={int(mt)} -> lost kick {verdict} ({n} states)")
