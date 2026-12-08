import random, importlib.util, io, contextlib
spec = importlib.util.spec_from_file_location("m", "sleep-model.py")
src = open("sleep-model.py").read().replace("\nmain()\n", "\n")
m = {}
exec(compile(src, "sleep-model.py", "exec"), m)
simulate = m["simulate"]
random.seed(7)
T = 60000
res = {}
ex = {}
for base in [0] + [random.randrange(0, 2**40) for _ in range(150)]:
    for phase in (0, 1, 2, 3, 5, 7, 8, 13, 50, 99, 100, 101, 104, 200):
        for gap in (0, 1, 5, 8, 50, 99, 100, 101, 250, 5000):
            for wd in (0, 3):
                for v in ("stock", "v3"):
                    unm, w, purges = simulate(v, T, base + gap + phase, gap, wd, base)
                    for i, lu in enumerate(sorted(unm)):
                        k = (v, "batch%d" % (i + 1), "single" if gap == 0 else "two", "work pending" if wd else "work done at once")
                        late = unm[lu] - (lu + T)
                        if late > res.get(k, -1):
                            res[k] = late
                            ex[k] = (base % 8, phase, gap)
for k in sorted(res):
    print(k, "max lateness", res[k], "jiffies; example (base%8, phase, gap) =", ex[k])
