import asyncio, os, sys, random, unittest.mock
sys.path.insert(0, os.environ["QUBES_TREE"])
class _FakePopen:
    returncode = 0
    def __init__(self,*a,**k): pass
    def __enter__(self): return self
    def __exit__(self,*a): return False
    def communicate(self): return b"{\"report\": [{\"lv\": []}]}", b""
with unittest.mock.patch("subprocess.Popen", _FakePopen):
    import qubes.storage.lvm as lvm
def run(seed, n, cancel=False, fail=0.0):
    rnd = random.Random(seed)
    st = {"gen":0,"calls":0,"stale":0,"maxpar":0,"par":0}
    async def fake(log=None):
        st["calls"]+=1; st["par"]+=1; st["maxpar"]=max(st["maxpar"],st["par"])
        seen = st["gen"]
        try:
            await asyncio.sleep(rnd.uniform(0.0005,0.01))
            if rnd.random() < fail:
                raise lvm.qubes.exc.StoragePoolException("x")
        finally:
            st["par"]-=1
        return {"generation": seen}
    async def op(d):
        await asyncio.sleep(d)
        st["gen"]+=1; mine=st["gen"]
        while True:
            try:
                await lvm.reset_cache_coro(); break
            except lvm.qubes.exc.StoragePoolException:
                continue
        if lvm.size_cache["generation"] < mine: st["stale"]+=1
    async def main():
        tasks=[asyncio.ensure_future(op(rnd.uniform(0,0.03))) for _ in range(n)]
        if cancel:
            await asyncio.sleep(0.012)
            for t in rnd.sample(tasks, n//3): t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        # one more op after everything: must still work (no deadlock / stuck counters)
        await asyncio.wait_for(op(0), 2)
    with unittest.mock.patch.object(lvm,"init_cache_coro",fake):
        asyncio.run(main())
    return st, lvm.size_cache["generation"]
tot={"stale":0,"final_old":0,"calls":0,"ops":0,"maxpar":0}
for seed in range(300):
    for cancel,fail in ((False,0),(True,0),(False,0.2),(True,0.2)):
        st,final = run(seed, 12, cancel, fail)
        tot["stale"]+=st["stale"]; tot["calls"]+=st["calls"]; tot["ops"]+=13
        tot["maxpar"]=max(tot["maxpar"],st["maxpar"])
        if final != st["gen"]: tot["final_old"]+=1
print(os.environ["QUBES_TREE"].split("/")[-1], tot)
