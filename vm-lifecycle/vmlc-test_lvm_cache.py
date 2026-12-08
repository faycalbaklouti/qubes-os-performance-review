"""Logic test for qubes.storage.lvm.reset_cache_coro (run with QUBES_TREE=<dir>).

Simulates the volumes of one qube finishing their LVM operations
concurrently (as Storage.start()/stop() do) and checks:
  * correctness: after reset_cache_coro() returns, the cache reflects the
    caller's own completed LVM change (a refresh that started after it);
  * cost: how many `lvs` (init_cache_coro) calls were made.
"""
import asyncio
import os
import sys
import unittest.mock

import pytest

sys.path.insert(0, os.environ["QUBES_TREE"])


class _FakePopen:
    returncode = 0

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def communicate(self):
        return b'{"report": [{"lv": []}]}', b""


with unittest.mock.patch("subprocess.Popen", _FakePopen):
    import qubes.storage.lvm as lvm  # noqa: E402


def _run(n_volumes, op_times, lvs_time, fail_first=False):
    state = {"lvm_generation": 0, "lvs_calls": 0, "failed": False}

    async def fake_init_cache_coro(log=None):
        state["lvs_calls"] += 1
        seen = state["lvm_generation"]  # lvs reads metadata when it starts
        await asyncio.sleep(lvs_time)
        if fail_first and not state["failed"]:
            state["failed"] = True
            raise lvm.qubes.exc.StoragePoolException("simulated lvs failure")
        return {"generation": seen}

    async def volume_op(delay):
        await asyncio.sleep(delay)  # e.g. lvcreate/lvremove of this volume
        state["lvm_generation"] += 1
        mine = state["lvm_generation"]
        try:
            await lvm.reset_cache_coro()
        except lvm.qubes.exc.StoragePoolException:
            await lvm.reset_cache_coro()  # caller-level retry, as on next op
        assert lvm.size_cache["generation"] >= mine, (
            "stale cache: change %d not visible (cache generation %d)"
            % (mine, lvm.size_cache["generation"]))

    async def main():
        await asyncio.gather(*(volume_op(t) for t in op_times[:n_volumes]))

    with unittest.mock.patch.object(lvm, "init_cache_coro", fake_init_cache_coro):
        asyncio.run(main())
    return state["lvs_calls"]


def test_correct_and_counted_start_pattern():
    # lab trace of qube start: volatile/private/root lvcreate finished at
    # 0.18/0.32/0.49 s, each lvs took ~0.15-0.3 s
    calls = _run(3, [0.018, 0.032, 0.049], 0.03)
    print("lvs calls for 3 concurrent volume starts:", calls)
    assert calls <= 2


def test_correct_when_ops_far_apart():
    calls = _run(3, [0.0, 0.2, 0.4], 0.03)
    assert calls == 3  # nothing to share, nothing skipped


def test_failed_refresh_is_not_reused():
    _run(3, [0.0, 0.001, 0.002], 0.02, fail_first=True)


@pytest.mark.parametrize("n", [2, 5, 10])
def test_many_concurrent(n):
    calls = _run(n, [0.001 * i for i in range(n)], 0.02)
    assert calls <= 2


def test_final_cache_not_older_than_last_change():
    """An lvs that started earlier but exits later must not overwrite the
    result of a newer one (overlapping refreshes in unpatched code)."""
    state = {"gen": 0, "calls": 0}

    async def fake_init_cache_coro(log=None):
        state["calls"] += 1
        seen = state["gen"]
        await asyncio.sleep(0.05 if state["calls"] == 1 else 0.01)
        return {"generation": seen}

    async def volume_op(delay):
        await asyncio.sleep(delay)
        state["gen"] += 1
        await lvm.reset_cache_coro()

    async def main():
        await asyncio.gather(volume_op(0), volume_op(0.005))

    with unittest.mock.patch.object(lvm, "init_cache_coro", fake_init_cache_coro):
        asyncio.run(main())
    assert lvm.size_cache["generation"] == state["gen"]
