#!/usr/bin/env python3
import ast
import bisect
import importlib.util
import json
import logging
import re
import statistics
import sys
import types
from pathlib import Path

from f3blib import ARMS, CAP_KIB, MIB, RUNS, arm_of, load, mode_of, repeats, series_of

EPS = 0.002
LEFT = 50 * 1024 * 1024
QUBE_MAX = 4096000 * 1024
DOM0_MAX = 4096 * MIB
STAT_DOM = re.compile(r"^stat: dom '(\d+)' act=(\d+) pref=(\d+) last_target=(\d+)(.*)$")
STAT_REQ = re.compile(r"^stat: xenfree=(-?\d+) memset_reqs=(\[.*\])$")
MEMSET = re.compile(r"^mem-set domain (\d+) to (-?\d+)$")
ENOUGH = re.compile(r"^balance_when_enough_mem\(xen_free_mem=(-?\d+), total_mem_pref=(\d+), total_available_mem=(-?\d+)\)")
LOW = re.compile(r"^balance_when_low_on_mem\(xen_free_mem=(-?\d+), total_mem_pref_acceptors=(\d+), donors=(\[.*?\]), acceptors=(\[.*?\])\)")
CONF = re.compile(r"MIN_PREFMEM=(\d+) DOM0_MEM_BOOST=(\d+) CACHE_FACTOR=([\d.]+)")


def load_code(stock_dir, patched_dir, extra):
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
    real_mem_info = algo.mem_info

    def mem_info(xen_free_mem, dom_dict):
        info = real_mem_info(xen_free_mem, dom_dict)
        if LOGGED_TOTALS:
            info.update(LOGGED_TOTALS)
        return info

    algo.mem_info = mem_info
    return (algo, ds, mod("ss_stock", stock_dir + "/systemstate.py"), mod("ss_patched", patched_dir + "/systemstate.py"),
            [(label, mod("ss_x_" + label, path)) for label, path in extra])


LOGGED_TOTALS = {}


class Applied(Exception):
    pass


class Driver:
    def __init__(self, label, module, clock, quiet):
        self.label = label
        self.keep_max = label.endswith("K")
        self.has_max = False
        self.xenfree = 0
        self.reqs = None
        self.forced = 0
        self.forced_by_hand = 0
        module.time = types.SimpleNamespace(monotonic=lambda: clock["now"], sleep=lambda s: None)
        st = module.SystemState()
        st.log = quiet
        st.refresh_mem_actual = lambda domid_list=None: None
        st.get_free_xen_mem = lambda: self.xenfree
        st.update_avail_mem_file = lambda xenfree: None
        st.print_stats = self.applied
        self.st = st
        self.has_max = hasattr(st, "last_balance_max")

    def applied(self, xenfree, memset_reqs):
        self.reqs = memset_reqs
        raise Applied()

    def call(self, doms, xenfree, totals):
        self.st.dom_dict = doms
        self.xenfree = xenfree
        self.reqs = None
        LOGGED_TOTALS.clear()
        LOGGED_TOTALS.update(totals)
        try:
            self.st.do_balance()
        except Applied:
            return True
        finally:
            LOGGED_TOTALS.clear()
        return False

    def snapshot(self):
        st = self.st
        return (st.last_balance_time, st.deferred_balance_time, dict(st.last_balance_used),
                dict(st.last_balance_max) if self.has_max else None)

    def restore(self, saved):
        st = self.st
        st.last_balance_time, st.deferred_balance_time, st.last_balance_used = saved[0], saved[1], dict(saved[2])
        if self.has_max:
            st.last_balance_max = dict(saved[3])

    def decide(self, make_doms, xenfree, totals, logged_applied, now):
        saved = self.snapshot()
        own = self.call(make_doms(), xenfree, totals)
        reqs = self.reqs
        prev_max = dict(saved[3]) if self.has_max else {}
        if logged_applied and not own:
            self.forced += 1
            self.st.last_balance_time = None
            if not self.call(make_doms(), xenfree, totals):
                self.forced_by_hand += 1
                doms = make_doms()
                self.st.last_balance_time = now
                self.st.deferred_balance_time = None
                self.st.last_balance_used = {d: s.mem_used for d, s in doms.items() if s.mem_used is not None}
                if self.has_max:
                    self.st.last_balance_max = {d: s.mem_max for d, s in doms.items() if s.mem_max is not None}
        elif own and not logged_applied:
            kept = dict(self.st.last_balance_max) if self.keep_max and self.has_max else None
            self.restore(saved)
            if kept is not None:
                self.st.last_balance_max = kept
        return own, reqs, prev_max


def decision_blocks(journal):
    blocks = []
    cur = None
    for t, unit, msg in journal:
        if msg.startswith("balance_when_enough_mem(") or msg.startswith("balance_when_low_on_mem("):
            cur = {"t": t, "msg": msg, "stat": {}, "order": [], "memsets": [], "req": None, "xenfree": None, "last_line_t": t}
            blocks.append(cur)
            continue
        if cur is None:
            continue
        cur["last_line_t"] = t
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
            cur["memsets"].append((t, m.group(1), int(m.group(2))))
    return blocks


def make_dom(ds, domid, used, act, last_target, mem_max):
    d = ds.DomainState(domid)
    d.mem_used = used
    d.mem_actual = act
    d.mem_current = act
    d.last_target = last_target
    d.mem_max = mem_max
    return d


def invert_pref(algo, ds, domid, pref, mem_max):
    boost = algo.DOM0_MEM_BOOST if domid == "0" else 0
    guess = int(round((pref - boost) / algo.CACHE_FACTOR / 1024))
    for kb in (guess, guess - 1, guess + 1, guess - 2, guess + 2):
        if algo.pref_mem(make_dom(ds, domid, kb * 1024, 0, 0, mem_max)) == pref:
            return kb * 1024
    return None


def fifo_offset(blocks, start, events, by, used0, order, algo, ds, max_of):
    ev_t = [e[0] for e in events]
    hi = bisect.bisect_right(ev_t, blocks[start]["t"]) - 1 - start
    best = None
    for off in range(hi - 800, hi + 3):
        pref = {d: algo.pref_mem(make_dom(ds, d, used0[d], 0, 0, max_of(d, blocks[start]["t"]))) for d in order}
        ok = n = 0
        for k in range(start + 1, min(len(blocks), start + 400)):
            j = k + off
            if not 0 <= j < len(events) or events[j][0] > blocks[k]["t"] + EPS:
                break
            m = ENOUGH.match(blocks[k]["msg"])
            if not m:
                continue
            d = events[j][1]
            ts, vs = by[d]
            i = bisect.bisect_right(ts, blocks[k]["t"] + EPS) - 1
            pref[d] = algo.pref_mem(make_dom(ds, d, vs[i] * 1024, 0, 0, max_of(d, blocks[k]["t"])))
            n += 1
            ok += sum(pref.values()) == int(m.group(2))
        if n >= 100 and (best is None or ok / n > best[0]):
            best = (ok / n, off, n)
    return best


def replay(run, code, out):
    algo, ds, ss_stock, ss_patched, extra = code
    name = run["name"]
    arm = arm_of(name)
    g = run["grower"]
    for t, unit, msg in run["J"]:
        m = CONF.search(msg)
        if m:
            algo.MIN_PREFMEM, algo.DOM0_MEM_BOOST, algo.CACHE_FACTOR = int(m.group(1)), int(m.group(2)), float(m.group(3))
            break
    hp_t = [t for t, dom, kb in run["HP"] if dom == g]
    hp_v = [kb for t, dom, kb in run["HP"] if dom == g]

    def max_of(dom, t, slack=0.0):
        if dom == "0":
            return DOM0_MAX
        if dom != g:
            return QUBE_MAX
        j = bisect.bisect_right(hp_t, t + slack) - 1
        return (hp_v[j] if j >= 0 else CAP_KIB) * 1024

    blocks = decision_blocks(run["J"])
    start = next(k for k, b in enumerate(blocks) if b["req"] is not None and len(b["stat"]) == len(run["names"]))
    b0 = blocks[start]
    order = b0["order"]
    used, last_target = {}, {}
    for dom in order:
        used[dom] = invert_pref(algo, ds, dom, b0["stat"][dom]["pref"], max_of(dom, b0["t"]))
        if used[dom] is None:
            raise SystemExit("%s: cannot invert pref of dom %s at the first full balance" % (name, dom))
        last_target[dom] = b0["stat"][dom]["last_target"]
    events = run["MI"]
    ev_t = [e[0] for e in events]
    by = {}
    for t, dom, kb in events:
        by.setdefault(dom, ([], []))
        by[dom][0].append(t)
        by[dom][1].append(kb)
    p = bisect.bisect_right(ev_t, b0["t"] + EPS)
    fifo = fifo_offset(blocks, start, events, by, used, order, algo, ds, max_of) if arm == "stock" else None
    run["fifo"] = fifo
    samples = run["S"]
    st = [s[0] for s in samples]
    reps = repeats(run)
    quiet = logging.getLogger("f3breplay.quiet")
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
    drivers = [Driver(label, module, clock, quiet) for label, module in extra]
    interval = ss_patched.MIN_SURPLUS_BALANCE_INTERVAL_S
    growth_limit = ss_patched.MAX_GROWTH_WITHOUT_BALANCE
    last_balance_max = {}
    recs = []
    for block_index, b in enumerate(blocks[start:], start):
        t = b["t"]
        low = LOW.match(b["msg"])
        enough = ENOUGH.match(b["msg"])
        applied = b["req"] is not None
        xen_free_arg = int((low or enough).group(1))
        xenfree = xen_free_arg + LEFT

        def current_value(dom, slack):
            ts, vs = by.get(dom, ([], []))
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

        def state_with(used_now, act_now, slack):
            return {d: make_dom(ds, d, used_now[d], act_now[d], last_target[d], max_of(d, t, slack)) for d in order}

        def totals_match(used_now, act_now, slack):
            info = algo.mem_info(xen_free_arg, state_with(used_now, act_now, slack))
            if enough:
                return info["total_mem_pref"] == int(enough.group(2)) and (
                    not applied or info["total_available_mem"] == int(enough.group(3)))
            return (info["total_mem_pref_acceptors"] == int(low.group(2)) and info["donors"] == ast.literal_eval(low.group(3))
                    and info["acceptors"] == ast.literal_eval(low.group(4)))

        act_before, act_after = acts("before"), acts("after")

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
        attribution = "unverified"
        max_slack = 0.0
        fifo_mode = fifo is not None and fifo[0] >= 0.9
        event_lag = None
        if fifo_mode and block_index > start:
            j = block_index + fifo[1]
            consumed, event_dom = 0, None
            used_now = dict(used)
            if 0 <= j < len(events) and events[j][0] <= t + EPS:
                consumed, event_dom = 1, events[j][1]
                event_lag = t - events[j][0]
                options = []
                for back in (-EPS, 0.004, 0.02, 0.1):
                    value = current_value(event_dom, -back)
                    if value is not None and value not in options:
                        options.append(value)
                for hp_slack in (0.0, -0.006):
                    for value in options:
                        u = dict(used)
                        u[event_dom] = value
                        if totals_match(u, act_before, hp_slack) or totals_match(u, act_after, hp_slack):
                            used_now, attribution, max_slack = u, "exact", hp_slack
                            break
                    if attribution == "exact":
                        break
                if attribution != "exact" and options:
                    used_now[event_dom] = options[0]
            p = max(p, j + 1)
        else:
            for slack, label in ((EPS, "exact"), (0.03, "exact, event logged up to 30 ms after the decision")):
                for hp_slack in (0.0, -0.006):
                    for n, u in candidates_with(slack):
                        if totals_match(u, act_before, hp_slack) or totals_match(u, act_after, hp_slack):
                            chosen = (n, u)
                            attribution = label
                            max_slack = hp_slack
                            break
                    if chosen is not None:
                        break
                if chosen is not None:
                    break
            if chosen is None:
                chosen = candidates_with(EPS)[0]
            consumed, used_now = chosen
            event_dom = events[p][1] if consumed > 0 else None
            if consumed > 0:
                event_lag = t - events[p][0]
            p += consumed
        used.update(used_now)
        if applied:
            pref_ok = all(algo.pref_mem(make_dom(ds, d, used[d], 0, 0, max_of(d, t, max_slack))) == b["stat"][d]["pref"] for d in order)
            if not pref_ok:
                alt = all(algo.pref_mem(make_dom(ds, d, used[d], 0, 0, max_of(d, t, -0.006))) == b["stat"][d]["pref"] for d in order)
                if alt:
                    max_slack = -0.006
                else:
                    attribution = "resynced from stat lines"
                    if not fifo_mode:
                        p = bisect.bisect_right(ev_t, t + EPS)
                    for d in order:
                        fixed = invert_pref(algo, ds, d, b["stat"][d]["pref"], max_of(d, t, max_slack))
                        if fixed is not None:
                            used[d] = fixed
            for d in order:
                if b["stat"][d]["last_target"] != last_target[d]:
                    attribution += "; last_target of %s differs" % d
                    last_target[d] = b["stat"][d]["last_target"]
        def request_for(state):
            if enough:
                return algo.balance_when_enough_mem(state, xen_free_arg, int(enough.group(2)), int(enough.group(3)))
            return algo.balance(xen_free_arg, state)

        doms = state_with(used, act_before, max_slack)
        req = request_for(doms)
        if applied and req != b["req"] and max_slack == 0.0:
            alt_doms = state_with(used, act_before, -0.006)
            alt_req = request_for(alt_doms)
            if alt_req == b["req"]:
                doms, req, max_slack = alt_doms, alt_req, -0.006
        info = algo.mem_info(xen_free_arg, doms)
        pref_sum_ok = True
        if enough:
            pref_sum_ok = info["total_mem_pref"] == int(enough.group(2))
            info["total_available_mem"] = int(enough.group(3))
        stock_state.dom_dict = doms
        patched_state.dom_dict = doms
        stock_apply = bool(stock_state.is_balance_req_significant(req, xenfree))
        urgent = bool(patched_state.is_balance_req_urgent(req, xenfree))
        sig = bool(patched_state.is_balance_req_significant(req, xenfree))
        clock["now"] = t
        totals = {"total_mem_pref": int(enough.group(2)), "total_available_mem": int(enough.group(3))} if enough else {}
        real = {}
        for driver in drivers:
            slack_now = max_slack
            own_apply, own_reqs, prev_max = driver.decide(lambda: state_with(used, act_before, slack_now), xenfree, totals, applied, t)
            real[driver.label + "_apply"] = own_apply
            real[driver.label + "_g_req_MiB"] = None if own_reqs is None else round(dict(own_reqs).get(g, 0) / MIB, 1)
            real[driver.label + "_req_is_logged"] = None if own_reqs is None or not applied else own_reqs == b["req"]
            real[driver.label + "_g_prev_max_MiB"] = None if g not in prev_max else round(prev_max[g] / MIB)
        reason = "not asked"
        postponed = False
        if patched_state.last_balance_time is None:
            would_postpone, reason = False, "no balance yet"
        elif t >= patched_state.last_balance_time + interval:
            would_postpone, reason = False, "interval elapsed"
        else:
            would_postpone, reason = True, "postponed"
            for domid, dom in doms.items():
                before = patched_state.last_balance_used.get(domid)
                if before is None:
                    would_postpone, reason = False, "first report"
                    break
                if dom.last_target < dom.mem_max and min(dom.mem_used, dom.mem_max) - min(before, dom.mem_max) > growth_limit:
                    would_postpone, reason = False, "growth bypass"
                    break
            if would_postpone and info["total_available_mem"] <= 0:
                would_postpone, reason = False, "low memory"
        real_postpone = None
        if not urgent and sig:
            saved = patched_state.deferred_balance_time
            real_postpone = bool(patched_state.postpone_balance(xenfree))
            if arm != "patched":
                patched_state.deferred_balance_time = saved
            postponed = real_postpone
        raised = [d for d in order if max_of(d, t, max_slack) > last_balance_max.get(d, max_of(d, t, max_slack))]
        raised_capped = [d for d in raised if last_target[d] >= last_balance_max[d]]
        patched_apply = urgent or (sig and not would_postpone)
        fixed_apply = urgent or (sig and not (would_postpone and not raised))
        fixed_capped_apply = urgent or (sig and not (would_postpone and not raised_capped))
        own = patched_apply if arm == "patched" else stock_apply
        req_match = None
        if applied:
            req_match = "exact" if req == b["req"] else "differs"
        rep_i = rel = None
        phase = "rest"
        for rp in reps:
            if rp["begin"] <= t < rp["end"] + 10:
                rep_i, rel = rp["i"], t - rp["raise"]
        changes = dict((d, m - last_target[d]) for d, m in req)
        rec = {"run": name, "arm": arm, "mode": mode_of(name), "series": series_of(name), "t": t, "rep": rep_i,
               "rel_raise": None if rel is None else round(rel, 3), "kind": "low" if low else "enough",
               "branch_ok": ("low" if info["total_available_mem"] <= 0 else "enough") == ("low" if low else "enough"),
               "pref_sum_ok": pref_sum_ok,
               "applied": applied, "stock_apply": stock_apply, "urgent": urgent, "sig": sig, "would_postpone": would_postpone,
               "reason": reason, "real_postpone_agrees": real_postpone is None or real_postpone == would_postpone,
               "patched_apply": patched_apply, "fixed_apply": fixed_apply, "fixed_capped_apply": fixed_capped_apply,
               "raised": [run["names"].get(d, d) for d in raised], "own_rule_matches_actual": own == applied,
               "attribution": attribution, "consumed": consumed, "event_dom": run["names"].get(event_dom, event_dom) if event_dom else None,
               "event_lag_s": None if event_lag is None else round(event_lag, 3),
               "backlog": bisect.bisect_right(ev_t, t) - p,
               "req_match": req_match, "hp_slack": max_slack,
               "g_used_MiB": round(used[g] / MIB, 1), "g_last_target_MiB": round(last_target[g] / MIB, 1),
               "g_max_MiB": round(max_of(g, t, max_slack) / MIB), "g_req_MiB": round(dict(req).get(g, 0) / MIB, 1),
               "g_pref_MiB": round(algo.pref_mem(doms[g]) / MIB, 1), "g_change_MiB": round(changes.get(g, 0) / MIB, 1),
               "g_growth_since_balance_MiB": round((min(used[g], doms[g].mem_max) - min(patched_state.last_balance_used.get(g, used[g]), doms[g].mem_max)) / MIB, 1),
               "since_balance_s": None if patched_state.last_balance_time is None else round(t - patched_state.last_balance_time, 3),
               "transfer_MiB": round(sum(abs(c) for c in changes.values()) / MIB, 1), "net_MiB": round(sum(changes.values()) / MIB, 1),
               "avail_MiB": round(info["total_available_mem"] / MIB, 1),
               "wait_s": round(b["memsets"][-1][0] - b["t"], 3) if applied and b["memsets"] else None,
               "g_memset_delay_s": next((round(tt - b["t"], 3) for tt, d, v in b["memsets"] if d == g), None),
               "g_memset_MiB": next((round(v / MIB, 1) for tt, d, v in b["memsets"] if d == g), None)}
        rec.update(real)
        recs.append(rec)
        out.write(json.dumps(rec) + "\n")
        for tt, dom, val in b["memsets"]:
            last_target[dom] = val
        if applied:
            patched_state.last_balance_time = t
            patched_state.deferred_balance_time = None
            patched_state.last_balance_used = dict(used)
            last_balance_max = {d: max_of(d, t, max_slack) for d in order}
    run["forced"] = {d.label: (d.forced, d.forced_by_hand) for d in drivers}
    return recs


def rng3(v):
    v = [x for x in v if x is not None]
    return "%g / %g / %g" % (min(v), round(statistics.median(v), 3), max(v)) if v else "-"


def main():
    runs_dir, stock_dir, patched_dir, out_path = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
    extra = [tuple(a.split("=", 1)) for a in sys.argv[5:]]
    labels = [label for label, path in extra]
    code = load_code(stock_dir, patched_dir, extra)
    logging.getLogger("qmemman").setLevel(logging.CRITICAL)
    allrecs = []
    runs = {}
    cap = CAP_KIB / 1024 + 1
    own_code = {"stock": "stockrule", "patched": "c2", "fix": "v3"}
    with open(out_path, "w") as out:
        for name in RUNS:
            run = load(runs_dir / name)
            runs[name] = run
            recs = replay(run, code, out)
            for r in recs:
                r["stockrule_apply"] = r["stock_apply"]
            allrecs += recs
            arm = arm_of(name)
            cells = []
            for label in ["stockrule"] + labels:
                same = sum(r[label + "_apply"] == r["applied"] for r in recs)
                cells.append("%s %d (+%d -%d)" % (label, same, sum(1 for r in recs if r[label + "_apply"] and not r["applied"]),
                                                  sum(1 for r in recs if not r[label + "_apply"] and r["applied"])))
            print("== %s: decisions %d, applied %d, requests equal to the logged ones %d, attribution exact %d | same outcome as the daemon (applied only by the code, only by the daemon): %s" % (
                name, len(recs), sum(r["applied"] for r in recs), sum(r["req_match"] == "exact" for r in recs),
                sum(r["attribution"].startswith("exact") for r in recs), " | ".join(cells)))

    print("\n== 1. which code gives what each arm's daemon did (series D, 1-4; decisions per arm)")
    for arm in ARMS:
        sel = [r for r in allrecs if r["arm"] == arm]
        print("%s runs: decisions %d, applied by the daemon %d" % (arm, len(sel), sum(r["applied"] for r in sel)))
        for label in ["stockrule"] + labels:
            same = sum(r[label + "_apply"] == r["applied"] for r in sel)
            print("   %-9s same outcome %d of %d | applied where the daemon did not %d | not applied where the daemon did %d%s" % (
                label, same, len(sel), sum(1 for r in sel if r[label + "_apply"] and not r["applied"]),
                sum(1 for r in sel if not r[label + "_apply"] and r["applied"]),
                "" if label == "stockrule" else " | applied requests equal to the logged ones %d of %d" % (
                    sum(1 for r in sel if r["applied"] and r[label + "_req_is_logged"]), sum(r["applied"] for r in sel))))
    print("per run: mismatches of each code against the daemon's outcome (the arm's own code should have the fewest)")
    wrong = 0
    for name in RUNS:
        recs = [r for r in allrecs if r["run"] == name]
        mism = {label: sum(r[label + "_apply"] != r["applied"] for r in recs) for label in ["stockrule"] + [l for l in labels if not l.endswith("K")]}
        best = min(mism.values())
        winners = sorted(k for k, v in mism.items() if v == best)
        mine = own_code[arm_of(name)]
        ok = mine in winners or (arm_of(name) == "fix" and "v4" in winners)
        wrong += not ok
        print("   %-16s %-7s %s | fewest: %s%s" % (name, arm_of(name), mism, ",".join(winners), "" if ok else "  <-- NOT the arm's own code"))
    print("runs whose daemon is not best matched by its own arm's code: %d" % wrong)

    print("\n== 2. v3 against v4 on every decision of every run")
    for a, b in (("v3", "v4"), ("v3K", "v4K"), ("c2", "v3")):
        if a not in labels or b not in labels:
            continue
        diff = [r for r in allrecs if r[a + "_apply"] != r[b + "_apply"]]
        by = {}
        for r in diff:
            by[r["arm"]] = by.get(r["arm"], 0) + 1
        print("%s against %s: decisions %d | different outcome %d %s | different request where both apply %d" % (
            a, b, len(allrecs), len(diff), by, sum(1 for r in allrecs if r[a + "_apply"] and r[b + "_apply"] and r[a + "_g_req_MiB"] != r[b + "_g_req_MiB"])))

    print("\n== 3. first applied balance after the raise that asks for more than 1500 MiB for the grower, per repeat")
    rows = []
    for name in RUNS:
        run = runs[name]
        arm = arm_of(name)
        for rp in repeats(run):
            sel = [r for r in allrecs if r["run"] == name and r["rep"] == rp["i"] and r["rel_raise"] is not None and r["rel_raise"] >= 0]
            lift = next((r for r in sel if r["applied"] and r["g_req_MiB"] > cap), None)
            item = {"run": name, "arm": arm, "rep": rp["i"], "lift": lift}
            if lift is None:
                print("%s r%d: no lift found" % (name, rp["i"]))
                rows.append(item)
                continue
            pre = [r for r in sel if r["t"] < lift["t"]]
            if arm == "stock":
                path = "stock: every significant request"
            elif lift["urgent"]:
                path = "urgent"
            elif lift["reason"] == "interval elapsed":
                path = "interval elapsed"
            elif lift["reason"] == "growth bypass":
                path = "growth bypass"
            elif lift["reason"] == "first report":
                path = "first report"
            elif lift["reason"] == "no balance yet":
                path = "no balance yet"
            elif lift["reason"] == "low memory":
                path = "low memory"
            elif arm == "fix" and lift.get("v3_apply") and not lift.get("c2_apply"):
                path = "raised maximum"
            else:
                path = "other (%s)" % lift["reason"]
            item.update({"path": path, "n_before": len(pre), "both": lift["urgent"] and lift["reason"] == "growth bypass"})
            for label in labels:
                first = next((r for r in sel if r[label + "_apply"] and (r[label + "_g_req_MiB"] or 0) > cap), None)
                item[label] = first
            rows.append(item)
            print("%s r%d: daemon +%.3f s via %s (urgent %s, PR postpone test: %s, significant %s) asked %.0f MiB, use seen %.0f MiB, +%.0f MiB since the last balance, last balance %s s before | decisions between the raise and it: %d | its own code first applies at: %s" % (
                name, rp["i"], lift["rel_raise"], path, lift["urgent"], lift["reason"], lift["sig"], lift["g_req_MiB"], lift["g_used_MiB"],
                lift["g_growth_since_balance_MiB"], lift["since_balance_s"], len(pre),
                " ".join("%s +%s" % (label, None if item[label] is None else item[label]["rel_raise"]) for label in labels if not label.endswith("K"))))
    for arm in ARMS:
        for series, title in ((("3", "4"), "series 3 and 4"), (("1", "2"), "series 1 and 2"), (("D",), "dry series")):
            items = [it for it in rows if it["arm"] == arm and series_of(it["run"]) in series and it["lift"]]
            if not items:
                continue
            paths = {}
            for it in items:
                paths[it["path"]] = paths.get(it["path"], 0) + 1
            print("-- %s, %s, every repeat (%d): path %s | urgent and growth bypass both true: %d | lift s %s | asked MiB %s | decisions between the raise and the lift %s" % (
                arm, title, len(items), paths, sum(1 for it in items if it["both"]), rng3([it["lift"]["rel_raise"] for it in items]),
                rng3([it["lift"]["g_req_MiB"] for it in items]), rng3([it["n_before"] for it in items])))
            for label in labels:
                if label.endswith("K"):
                    continue
                got = [it[label] for it in items if it[label]]
                same = sum(1 for it in items if it[label] is not None and it[label]["t"] == it["lift"]["t"])
                print("      %s on these states: first such balance at s %s, asks MiB %s | the same decision as the daemon's in %d of %d" % (
                    label, rng3([r["rel_raise"] for r in got]), rng3([r[label + "_g_req_MiB"] for r in got]), same, len(items)))

    print("\n== 4. per-repeat path table (run rep arm path lift_s request_MiB) for the comparison with the lane's classification")
    for it in rows:
        if it["lift"]:
            print("PATH %s %d %s | %s | %.3f | %.0f" % (it["run"], it["rep"], it["arm"], it["path"], it["lift"]["rel_raise"], it["lift"]["g_req_MiB"]))

    print("\n== totals")
    print("decisions %d | applied %d | per arm %s" % (len(allrecs), sum(r["applied"] for r in allrecs),
                                                     {arm: sum(1 for r in allrecs if r["arm"] == arm) for arm in ARMS}))


main()
