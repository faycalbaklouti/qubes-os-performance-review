import sys, json
import sim as S
from logparse import parse
import replay11121 as R
P = parse("qmemman2.log")
tree = sys.argv[1]
for variant, interval in (("base", None), ("fixA", None), ("full", 5), ("full", 3), ("full", 10)):
    for rate, instant in ((1000, False), (100000, True)):
        sim, span = R.build("variants/" + variant, tree, P, interval, rate, instant)
        sim.run(span + 0.5)
        r = sim.summary(span)
        print("%-5s N=%-4s %-8s rebal %4d memsets %5d noop %4d gross %7.0f MiB lock-sleep %5.1fs busy %3.0f%% wait %3.0f/%3.0f ms stuck %d minhead %+5.0f below15 %.1f press %.1f timer %d availerr %.0f/%.0f" % (
            variant, interval, "inst" if instant else "1G/s", r["balances"], r["memsets"], r["memset_noop"], r["gross_target_mib"],
            r["lock_sleep_s"], 100*r["lock_busy_frac"], r["lock_wait_mean_ms"], r["lock_wait_p95_ms"], r["stuck_balance"],
            r["headroom_min_mib"], r["below15_qs"], r["pressure_qs"], r["timer_fired"], r["avail_err_mean_mib"], r["avail_err_max_mib"]), flush=True)
