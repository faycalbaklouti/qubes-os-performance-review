# verify-fable: does a qube s reported "used" follow its own target in the upstream #11121 log?
import re, sys, datetime, collections
MiB = 1 << 20
tgt = {}; used = {}; since = collections.defaultdict(int); agree = collections.Counter(); rows = collections.defaultdict(list)
for line in open(sys.argv[1], errors="replace"):
    m = re.match(r"\S+ (\d\d):(\d\d):(\d\d),(\d{3}) \S+: (.*)", line)
    if not m: continue
    ts = int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000; msg = m.group(5)
    mm = re.match(r"mem-set domain (\d+) to (\d+)", msg)
    if mm:
        d, v = mm.group(1), int(mm.group(2))
        if d in tgt: since[d] += v - tgt[d]
        tgt[d] = v; continue
    mm = re.match(r"refresh_meminfo\(domid=(\d+), untrusted_meminfo_key=b\x27(\d+)\x27\)", msg)
    if mm:
        d, u = mm.group(1), int(mm.group(2)) * 1024
        if d in used and d in tgt and ts > 29 * 60 + 56:
            du = u - used[d]; dt = since[d]
            if dt != 0 and du != 0:
                agree[(d, (du > 0) == (dt > 0))] += 1
            rows[d].append((ts, u / MiB, du / MiB, dt / MiB, tgt[d] / MiB))
        used[d] = u; since[d] = 0
for d in sorted(rows, key=lambda d: -len(rows[d]))[:5]:
    a, b = agree[(d, True)], agree[(d, False)]
    r = rows[d]
    ratio = [x[2] / x[3] for x in r if abs(x[3]) > 50]
    ratio.sort()
    print("dom %s: %d own meminfo updates; sign(d used) == sign(own target change since previous update): %d of %d (%.0f%%); used range %.0f-%.0f MiB; median d_used/d_target %.2f" % (
        d, len(r), a, a + b, 100.0 * a / max(1, a + b), min(x[1] for x in r), max(x[1] for x in r), ratio[len(ratio) // 2] if ratio else 0))
d = sorted(rows, key=lambda d: -len(rows[d]))[0]
print("sample series dom %s: t(s)  used  d_used  own_target_change_since_prev_update  target (MiB)" % d)
for x in rows[d][20:38]:
    print("  %7.2f %5.0f %+5.0f %+6.0f %6.0f" % x)
