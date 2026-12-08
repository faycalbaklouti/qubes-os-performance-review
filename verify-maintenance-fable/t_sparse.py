import io, sys, random, importlib.util
def load(tree, name):
    spec = importlib.util.spec_from_file_location(name, tree + "/qubes/tarwriter.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
a = load(sys.argv[1], "tw_a"); b = load(sys.argv[2], "tw_b")
B = a.BUF_SIZE
rnd = random.Random(7)
n = 0
for case in range(300):
    size = rnd.choice([0, 1, 511, 512, 513, B - 512, B - 1, B, B + 1, B + 512, 2 * B, 3 * B + 7, 5 * B, 5 * B + 1024])
    img = bytearray(size)
    for _ in range(rnd.randint(0, 6)):
        if not size: break
        start = rnd.choice([0, B - 1, B, B + 1, 2 * B - 512, 2 * B, rnd.randrange(size)]) % size
        ln = rnd.choice([1, 512, 513, B, B + 1, 2 * B])
        img[start:start + ln] = b"\x01" * len(img[start:start + ln])
    ma = list(a.get_sparse_map(io.BytesIO(bytes(img))))
    mb = list(b.get_sparse_map(io.BytesIO(bytes(img))))
    assert ma == mb, (case, size, ma, mb)
    n += 1
print("sparse maps identical in", n, "random cases")
