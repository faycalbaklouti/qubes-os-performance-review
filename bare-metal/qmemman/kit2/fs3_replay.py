#!/usr/bin/env python3
import ast
import bisect
import importlib.util
import json
import logging
import re
import sys
import types
from pathlib import Path

from fs3lib import MIB, RUNS, arm_of, level_of, load, repeats

EPS = 0.002
LEFT = 50 * 1024 * 1024
QUBE_MAX = 4096000 * 1024
DOM0_MAX = 2 ** 45
STAT_DOM = re.compile(r"^stat: dom '(\d+)' act=(\d+) pref=(\d+) last_target=(\d+)(.*)$")
STAT_REQ = re.compile(r"^stat: xenfree=(-?\d+) memset_reqs=(\[.*\])$")
MEMSET = re.compile(r"^mem-set domain (\d+) to (-?\d+)$")
ENOUGH = re.compile(r"^balance_when_enough_mem\(xen_free_mem=(-?\d+), total_mem_pref=(\d+), total_available_mem=(-?\d+)\)")
LOW = re.compile(r"^balance_when_low_on_mem\(xen_free_mem=(-?\d+), total_mem_pref_acceptors=(\d+), donors=(\[.*?\]), acceptors=(\[.*?\])\)")
CONF = re.compile(r"MIN_PREFMEM=(\d+) DOM0_MEM_BOOST=(\d+) CACHE_FACTOR=([\d.]+)")


def load_code(stock_dir, patched_dir):
    for name in ("xen", "xen.lowlevel", "xen.lowlevel.xc", "xen.lowlevel.xs", "qubes", "qubes.config", "qubes.qmemman"):
        sys.modules[name] = types.ModuleType(name)
    sys.modules["xen"].lowlevel = sys.modules["xen.lowlevel"]
    sys.modules["xen.lowlevel"].xc = sys.modules["xen.lowlevel.xc"]
    sys.modules["xen.lowlevel"].xs = sys.modules["xen.lowlevel.xs"]
    sys.modules["xen.lowlevel.xc"].xc = object
    sys.modules["xen.lowlevel.xc"].Error = Exception
    sys.modules["xen.lowlevel.xs"].xs = object
    sys.modules["qubes"].__path__ = []
    sys.modules["qubes.qmemman"].__path__ = []
    sys.modules["qubes"].config = sys.modules["qubes.config"]
    sys.modules["qubes"].qmemman = sys.modules["qubes.qmemman"]
    sys.modules["qubes.config"].qmemman_avail_mem_file = "/nonexistent/avail"

    def mod(name, path):
        spec = importlib.util.spec_from_file_location(name, path)
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
        return m

    algo = mod("qubes.qmemman.algo", stock_dir + "/algo.py")
    ds = mod("qubes.qmemman.domainstate", stock_dir + "/domainstate.py")
    sys.modules["qubes.qmemman"].algo = algo
    sys.modules["qubes.qmemman"].domainstate = ds
    return algo, ds, mod("ss_stock", stock_dir + "/systemstate.py"), mod("ss_patched", patched_dir + "/systemstate.py")


def decision_blocks(journal):
    blocks = []
    cur = None
    for t, unit, msg in journal:
        if msg.startswith("balance_when_enough_mem(") or msg.startswith("balance_when_low_on_mem("):
            cur = {"t": t, "msg": msg, "stat": {}, "order": [], "memsets": [], "req": None, "xenfree": None, "below_pref": False}
            blocks.append(cur)
            continue
        if cur is None:
            continue
        m = STAT_DOM.match(msg)
        if m:
            cur["stat"][m.group(1)] = {"act": int(m.group(2)), "pref": int(m.group(3)), "last_target": int(m.group(4)),
                                       "flags": m.group(5).strip()}
            cur["order"].append(m.group(1))
            continue
        m = STAT_REQ.match(msg)
        if m:
            cur["xenfree"] = int(m.group(1))
            cur["req"] = ast.literal_eval(m.group(2))
            continue
        m = MEMSET.match(msg)
        if m:
            cur["memsets"].append((m.group(1), int(m.group(2))))
            continue
        if "is below pref, allowing balance" in msg:
            cur["below_pref"] = True
    return blocks


def make_dom(ds, domid, used, act, last_target):
    d = ds.DomainState(domid)
    d.mem_used = used
    d.mem_actual = act
    d.mem_current = act
    d.last_target = last_target
    d.mem_max = DOM0_MAX if domid == "0" else QUBE_MAX
    return d


def invert_pref(algo, ds, domid, pref):
    boost = algo.DOM0_MEM_BOOST if domid == "0" else 0
    guess = int(round((pref - boost) / algo.CACHE_FACTOR / 1024))
    for kb in (guess, guess - 1, guess + 1, guess - 2, guess + 2):
        if algo.pref_mem(make_dom(ds, domid, kb * 1024, 0, 0)) == pref:
            return kb * 1024
    return None


def replay(run, code, out):
    algo, ds, ss_stock, ss_patched = code
    name = run["name"]
    arm = arm_of(name)
    for t, unit, msg in run["J"]:
        m = CONF.search(msg)
        if m:
            algo.MIN_PREFMEM, algo.DOM0_MEM_BOOST, algo.CACHE_FACTOR = int(m.group(1)), int(m.group(2)), float(m.group(3))
            break
    blocks = decision_blocks(run["J"])
    start = next(k for k, b in enumerate(blocks) if b["req"] is not None and len(b["stat"]) == len(run["names"]))
    b0 = blocks[start]
    order = b0["order"]
    used, last_target = {}, {}
    for dom in order:
        used[dom] = invert_pref(algo, ds, dom, b0["stat"][dom]["pref"])
        if used[dom] is None:
            raise SystemExit("%s: cannot invert pref of dom %s at the first full balance" % (name, dom))
        last_target[dom] = b0["stat"][dom]["last_target"]
    events = run["MI"]
    ev_t = [e[0] for e in events]
    by_dom = {}
    for t, dom, kb in events:
        by_dom.setdefault(dom, ([], []))
        by_dom[dom][0].append(t)
        by_dom[dom][1].append(kb)
    p = bisect.bisect_right(ev_t, b0["t"] + EPS)
    samples = run["S"]
    st = [s[0] for s in samples]
    reps = repeats(run)
    quiet = logging.getLogger("fs3replay.quiet")
    quiet.setLevel(logging.CRITICAL)
    patched_state = ss_patched.SystemState.__new__(ss_patched.SystemState)
    patched_state.log = quiet
    patched_state.last_balance_time = None
    patched_state.deferred_balance_time = None
    patched_state.last_balance_used = {}
    patched_state.last_avail_mem = None
    stock_state = ss_stock.SystemState.__new__(ss_stock.SystemState)
    stock_state.log = quiet
    clock = {"now": 0.0}
    ss_patched.time = types.SimpleNamespace(monotonic=lambda: clock["now"], sleep=lambda s: None)
    recs = []
    for b in blocks[start:]:
        t = b["t"]
        low = LOW.match(b["msg"])
        enough = ENOUGH.match(b["msg"])
        applied = b["req"] is not None

        def current_value(dom, slack):
            ts, vs = by_dom.get(dom, ([], []))
            j = bisect.bisect_right(ts, t + slack) - 1
            return vs[j] * 1024 if j >= 0 else None

        def acts(which):
            if applied:
                return {d: b["stat"][d]["act"] for d in order}
            k = bisect.bisect_right(st, t) - 1
            if which == "after" and k + 1 < len(samples):
                k += 1
            mem = samples[max(k, 0)][1]
            return {d: max(mem.get(d, 0) * 1024, last_target[d]) for d in order}

        def state_with(used_now, act_now):
            return {d: make_dom(ds, d, used_now[d], act_now[d], last_target[d]) for d in order}

        def totals_match(used_now, act_now):
            info = algo.mem_info(int((low or enough).group(1)), state_with(used_now, act_now))
            if enough:
                return info["total_mem_pref"] == int(enough.group(2)), info
            return (info["total_mem_pref_acceptors"] == int(low.group(2))
                    and info["donors"] == ast.literal_eval(low.group(3))
                    and info["acceptors"] == ast.literal_eval(low.group(4))), info

        act_before = acts("before")
        act_after = acts("after")

        def candidates_with(slack):
            found = []
            for n in (1, 2, 3):
                if p + n - 1 < len(events) and events[p + n - 1][0] <= t + slack:
                    u = dict(used)
                    for q in range(p, p + n):
                        value = current_value(events[q][1], slack)
                        if value is not None:
                            u[events[q][1]] = value
                    found.append((n, u))
            found.append((0, dict(used)))
            return found

        chosen = None
        attribution = "exact"
        for slack, label in ((EPS, "exact"), (0.03, "exact, event logged up to 30 ms after the decision")):
            for n, u in candidates_with(slack):
                if totals_match(u, act_before)[0] or (low and totals_match(u, act_after)[0]):
                    chosen = (n, u)
                    attribution = label
                    break
            if chosen is not None:
                break
        if chosen is None:
            attribution = "unverified"
            chosen = candidates_with(EPS)[0]
        consumed, used_now = chosen
        p += consumed
        used.update(used_now)
        if applied:
            pref_ok = all(algo.pref_mem(make_dom(ds, d, used[d], 0, 0)) == b["stat"][d]["pref"] for d in order)
            if not pref_ok:
                attribution = "resynced from stat lines"
                p = bisect.bisect_right(ev_t, t + EPS)
                for d in order:
                    fixed = invert_pref(algo, ds, d, b["stat"][d]["pref"])
                    if fixed is not None:
                        used[d] = fixed
            for d in order:
                last_target_logged = b["stat"][d]["last_target"]
                if last_target_logged != last_target[d]:
                    attribution += "; last_target of %s differs" % d
                    last_target[d] = last_target_logged
        xen_free_arg = int((low or enough).group(1))
        xenfree = xen_free_arg + LEFT
        variants = {}
        for which in ("before", "after"):
            a = acts(which)
            doms = state_with(used, a)
            info = algo.mem_info(xen_free_arg, doms)
            req = algo.balance(xen_free_arg, doms)
            stock_state.dom_dict = doms
            patched_state.dom_dict = doms
            stock_apply = bool(stock_state.is_balance_req_significant(req, xenfree))
            urgent = bool(patched_state.is_balance_req_urgent(req, xenfree))
            sig = bool(patched_state.is_balance_req_significant(req, xenfree))
            changes = [(d, m - last_target[d]) for d, m in req]
            transfer = sum(abs(c) for d, c in changes)
            net = sum(c for d, c in changes)
            over = [(d, a[d] - algo.pref_mem(doms[d])) for d in info["donors"] if a[d] - algo.pref_mem(doms[d]) >= 10 * MIB]
            variants[which] = {"doms": doms, "info": info, "req": req, "stock_apply": stock_apply, "urgent": urgent, "sig": sig,
                               "transfer": transfer, "net": net, "over": over,
                               "branch": "enough" if info["total_available_mem"] > 0 else "low",
                               "gain": {d: c for d, c in changes if d in info["acceptors"]} if info["total_available_mem"] <= 0 else {},
                               "avail": info["total_available_mem"]}
        v = variants["before"]
        robust = (variants["after"]["stock_apply"], variants["after"]["urgent"], variants["after"]["sig"]) == (v["stock_apply"], v["urgent"], v["sig"])
        clock["now"] = t
        patched_state.dom_dict = v["doms"]
        postponed = False
        if arm == "patched" and not v["urgent"] and v["sig"]:
            postponed = bool(patched_state.postpone_balance(xenfree))
        patched_apply_no_rl = v["urgent"] or v["sig"]
        patched_apply = v["urgent"] or (v["sig"] and not postponed)
        own = patched_apply if arm == "patched" else v["stock_apply"]
        req_match = None
        if applied:
            req_match = "exact" if v["req"] == b["req"] else "max diff %.3f MiB" % (
                max([abs(dict(v["req"]).get(d, 0) - m) for d, m in b["req"]] + [0]) / MIB) if [d for d, m in v["req"]] == [d for d, m in b["req"]] else "different domains"
        sum_act_err = None
        if enough and not applied:
            logged_sum_act = int(enough.group(3)) - xen_free_arg + int(enough.group(2))
            sum_act_err = (sum(act_before.values()) - logged_sum_act) / MIB
        phase, rep_i, rel = "rest", None, None
        for i, a0, e0, kv in reps:
            if a0 <= t < e0 + 10:
                rep_i, rel = i, t - a0
                alloc_s = float(kv.get("alloc_s", kv.get("alloc_3GiB_s", "0")))
                phase = "ramp" if t < a0 + alloc_s + 0.5 else ("hold" if t < e0 else "after")
        g = run["grower"]
        rec = {
            "run": name, "arm": arm, "level": level_of(name), "t": t, "rep": rep_i, "rel": None if rel is None else round(rel, 3),
            "phase": phase, "kind": "low" if low else "enough", "branch_replayed": v["branch"], "applied": applied,
            "stock_apply": v["stock_apply"], "patched_urgent": v["urgent"], "patched_sig": v["sig"], "postponed": postponed,
            "patched_apply": patched_apply, "patched_apply_no_rl": patched_apply_no_rl, "own_rule_matches_actual": own == applied,
            "robust_to_sample": robust, "attribution": attribution, "consumed_events": consumed, "req_match": req_match,
            "sum_act_err_MiB": None if sum_act_err is None else round(sum_act_err, 2),
            "xen_free_arg_MiB": round(xen_free_arg / MIB, 2), "avail_MiB": round(v["avail"] / MIB, 1),
            "transfer_MiB": round(v["transfer"] / MIB, 2), "net_MiB": round(v["net"] / MIB, 2),
            "stock_value_MiB": round((v["transfer"] + abs(xenfree - LEFT)) / MIB, 1),
            "patched_value_MiB": round((v["transfer"] + abs(v["net"])) / MIB, 1),
            "donors_over_line": len(v["over"]), "donors_over_sum_MiB": round(sum(x for d, x in v["over"]) / MIB, 2),
            "donor_excess_max_MiB": round(max([v["doms"][d].mem_actual - algo.pref_mem(v["doms"][d]) for d in v["info"]["donors"]] + [0]) / MIB, 3),
            "n_acceptors": len(v["info"]["acceptors"]), "grower_gain_MiB": round(v["gain"].get(g, 0) / MIB, 2) if v["gain"] else None,
            "max_acceptor_gain_MiB": round(max(v["gain"].values()) / MIB, 2) if v["gain"] else None,
            "grower_used_MiB": round(used[g] / MIB, 1), "grower_act_MiB": round(v["doms"][g].mem_actual / MIB, 1),
            "grower_pref_MiB": round(algo.pref_mem(v["doms"][g]) / MIB, 1),
        }
        if low:
            squeezed = xen_free_arg - sum(x for d, x in v["over"])
            share = algo.pref_mem(v["doms"][g]) / v["info"]["total_mem_pref_acceptors"] if g in v["info"]["acceptors"] and v["info"]["total_mem_pref_acceptors"] else 0
            no_sub = min(int(0.999 * (v["doms"][g].mem_actual + share * xen_free_arg)), QUBE_MAX) - last_target[g] if g in v["info"]["acceptors"] else 0
            plus = min(int(0.999 * (v["doms"][g].mem_actual + share * (xen_free_arg + sum(x for d, x in v["over"])))), QUBE_MAX) - last_target[g] if g in v["info"]["acceptors"] else 0
            rec.update({"squeezed_MiB": round(squeezed / MIB, 2), "grower_gain_if_not_subtracted_MiB": round(no_sub / MIB, 2),
                        "grower_gain_if_added_MiB": round(plus / MIB, 2)})
        if enough and applied:
            holders = [d for d in order if d not in ("0", g)]
            excess = {d: dict(b["req"]).get(d, 0) - b["stat"][d]["pref"] for d in holders if d in dict(b["req"])}
            rec.update({"holder_target_excess_min_MiB": round(min(excess.values()) / MIB, 3) if excess else None,
                        "holder_target_excess_max_MiB": round(max(excess.values()) / MIB, 3) if excess else None,
                        "holders_target_over_line": sum(1 for x in excess.values() if x >= 10 * MIB),
                        "holder_dist_to_line_min_KiB": round(min(abs(x - 10 * MIB) for x in excess.values()) / 1024, 1) if excess else None})
        recs.append(rec)
        out.write(json.dumps(rec) + "\n")
        for dom, val in b["memsets"]:
            last_target[dom] = val
        if applied:
            patched_state.last_balance_time = t
            patched_state.deferred_balance_time = None
            patched_state.last_balance_used = dict(used)
    return recs


def main():
    runs_dir, stock_dir, patched_dir, out_path = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
    code = load_code(stock_dir, patched_dir)
    logging.getLogger("qmemman").setLevel(logging.CRITICAL)
    allrecs = []
    with open(out_path, "w") as out:
        for name in RUNS:
            recs = replay(load(runs_dir / name), code, out)
            allrecs += recs
            low = [r for r in recs if r["kind"] == "low"]
            en = [r for r in recs if r["kind"] == "enough"]
            print("== %s: decisions replayed %d (low %d, enough %d) | attribution exact %d, other %d | branch as logged %d of %d |"
                  " applied %d, request equal to the logged one in %d | own rule = actual outcome in %d of %d (low %d of %d, enough %d of %d) |"
                  " decisions that change with the next sample %d" % (
                      name, len(recs), len(low), len(en), sum(r["attribution"].startswith("exact") for r in recs),
                      sum(not r["attribution"].startswith("exact") for r in recs), sum(r["branch_replayed"] == r["kind"] for r in recs), len(recs),
                      sum(r["applied"] for r in recs), sum(r["req_match"] == "exact" for r in recs),
                      sum(r["own_rule_matches_actual"] for r in recs), len(recs), sum(r["own_rule_matches_actual"] for r in low), len(low),
                      sum(r["own_rule_matches_actual"] for r in en), len(en), sum(not r["robust_to_sample"] for r in recs)))
            for r in recs:
                if not r["own_rule_matches_actual"] or not r["attribution"].startswith("exact") or (r["applied"] and r["req_match"] != "exact"):
                    print("   NOTE t=%.3f rep=%s rel=%s %s applied=%s own=%s attribution=%s req_match=%s sum_act_err=%s robust=%s" % (
                        r["t"], r["rep"], r["rel"], r["kind"], r["applied"], r["patched_apply"] if r["arm"] == "patched" else r["stock_apply"],
                        r["attribution"], r["req_match"], r["sum_act_err_MiB"], r["robust_to_sample"]))

    print("\n== low-memory decisions: the two versions' rules on the same input (stock rule vs patched rule, which is never rate-limited here)")
    for lev in "ABC":
        for arm in ("stock", "patched"):
            sel = [r for r in allrecs if r["kind"] == "low" and r["level"] == lev and r["arm"] == arm]
            differ = [r for r in sel if r["stock_apply"] != r["patched_apply_no_rl"]]
            print("level %s %-7s low decisions %d | applied %d | both rules agree in %d | stock rule only %d | patched rule only %d | postponed by the rate limit %d" % (
                lev, arm, len(sel), sum(r["applied"] for r in sel), len(sel) - len(differ),
                sum(r["stock_apply"] and not r["patched_apply_no_rl"] for r in differ),
                sum(r["patched_apply_no_rl"] and not r["stock_apply"] for r in differ), sum(r["postponed"] for r in sel)))
            for r in differ:
                print("   DIFFER %s rep %s +%s s (%s): actual applied=%s | stock rule %s (value %.1f MiB) | patched rule %s (urgent %s, value %.1f MiB) |"
                      " transfer %.1f net %.1f xenfree-50 %.1f | donors over the line %d (%.1f MiB) | grower gain %s" % (
                          r["run"], r["rep"], r["rel"], r["phase"], r["applied"], r["stock_apply"], r["stock_value_MiB"],
                          r["patched_apply_no_rl"], r["patched_urgent"], r["patched_value_MiB"], r["transfer_MiB"], r["net_MiB"],
                          r["xen_free_arg_MiB"], r["donors_over_line"], r["donors_over_sum_MiB"], r["grower_gain_MiB"]))

    print("\n== enough-memory decisions: where the rate limit acted (patched runs), and one-step difference of the two significance rules")
    for lev in "ABC":
        for arm in ("stock", "patched"):
            sel = [r for r in allrecs if r["kind"] == "enough" and r["level"] == lev and r["arm"] == arm]
            by_phase = {}
            for r in sel:
                c = by_phase.setdefault(r["phase"], {"n": 0, "applied": 0, "postponed": 0, "stock_only": 0, "patched_only": 0})
                c["n"] += 1
                c["applied"] += r["applied"]
                c["postponed"] += r["postponed"]
                c["stock_only"] += r["stock_apply"] and not r["patched_apply_no_rl"]
                c["patched_only"] += r["patched_apply_no_rl"] and not r["stock_apply"]
            print("level %s %-7s %s" % (lev, arm, {k: by_phase[k] for k in ("rest", "ramp", "hold", "after") if k in by_phase}))

    print("\n== first low-memory decision of each repeat")
    count = {}
    for name in RUNS:
        for i in (1, 2, 3, 4):
            sel = [r for r in allrecs if r["run"] == name and r["rep"] == i and r["kind"] == "low"]
            if not sel:
                continue
            r = sel[0]
            key = (r["level"], r["arm"], "applied" if r["applied"] else "dropped")
            count[key] = count.get(key, 0) + 1
            later = [x for x in sel[1:] if x["applied"]]
            print("%s r%d +%.2f s %s | xenfree-50 %.1f MiB, donors over the 10 MiB line %d (sum %.1f MiB, largest excess %.3f MiB), squeezed %.1f |"
                  " grower gain %.1f MiB (%.1f if not subtracted, %.1f if added) | stock rule %s patched rule %s | later low decisions applied %d of %d" % (
                      name, i, r["rel"], "APPLIED" if r["applied"] else "dropped", r["xen_free_arg_MiB"], r["donors_over_line"],
                      r["donors_over_sum_MiB"], r["donor_excess_max_MiB"], r["squeezed_MiB"], r["grower_gain_MiB"] or 0,
                      r["grower_gain_if_not_subtracted_MiB"], r["grower_gain_if_added_MiB"], r["stock_apply"], r["patched_apply_no_rl"],
                      len(later), len(sel) - 1))
    print("first low-memory decision, counts:", {"%s %s %s" % k: v for k, v in sorted(count.items())})

    print("\n== low-memory decisions that the subtraction of the donors' excess turned from a grant of more than 15 MiB into less")
    for arm in ("stock", "patched"):
        sel = [r for r in allrecs if r["kind"] == "low" and r["arm"] == arm and r["donors_over_line"] > 0
               and (r["grower_gain_MiB"] or 0) <= 15 and r["grower_gain_if_not_subtracted_MiB"] > 15]
        print("%s: %d decisions in %d repeats: %s" % (arm, len(sel), len({(r["run"], r["rep"]) for r in sel}),
                                                      sorted({"%s r%s" % (r["run"], r["rep"]) for r in sel})))
        for r in sel[:40]:
            print("   %s r%s +%s s applied=%s xenfree-50 %.1f over %d (%.1f MiB) gain %.2f, %.1f if not subtracted" % (
                r["run"], r["rep"], r["rel"], r["applied"], r["xen_free_arg_MiB"], r["donors_over_line"], r["donors_over_sum_MiB"],
                r["grower_gain_MiB"] or 0, r["grower_gain_if_not_subtracted_MiB"]))

    print("\n== level C: the first balance of each growth (enough-memory path) and how close it left the holders to the 10 MiB donor line")
    for name in RUNS:
        if level_of(name) != "C":
            continue
        for i in (1, 2, 3, 4):
            sel = [r for r in allrecs if r["run"] == name and r["rep"] == i]
            first = next((r for r in sel if r["kind"] == "enough" and r["applied"]), None)
            if first is None:
                continue
            print("%s r%d +%.2f s: grower reported %.0f MiB, spare (total_available_mem) %.1f MiB | holder targets %.3f..%.3f MiB over preferred,"
                  " %d over the line, nearest holder %.1f KiB from it" % (
                      name, i, first["rel"], first["grower_used_MiB"], first["avail_MiB"], first["holder_target_excess_min_MiB"],
                      first["holder_target_excess_max_MiB"], first["holders_target_over_line"], first["holder_dist_to_line_min_KiB"]))


main()
