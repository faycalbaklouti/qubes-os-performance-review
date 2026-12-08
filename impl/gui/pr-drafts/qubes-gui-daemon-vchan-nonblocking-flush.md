# gui-common: ask for vchan read events only when the ring is full

**Draft, not live-tested.** Commit `cd45fdc` on `main` (`00f99c1` for `release4.3`; `gui-common/` is identical on
both). Evidence: source reading, a single-threaded model, and compile checks only. `qubes-guid` was not linked or
run with this change, and **no wakeup or CPU saving was measured**.

## What it changes

`write_data()` calls `libvchan_buffer_space()` for every message the daemon sends, and
`wait_for_vchan_or_argfd_once()` calls `write_data()` before every `poll()`. With the Xen backend,
`libxenvchan_buffer_space()` always asks the peer to signal after its next read from the ring
(`VCHAN_NOTIFY_READ`). So after every message it reads from dom0 (mouse motion, keys, crossing, focus, configure,
clipboard), the GUI agent sends an event back, which wakes up `qubes-guid` for nothing. The daemon needs that
event only while data waits in its double buffer for room in the ring.

- With the Xen backend, the double buffer is now flushed with a non-blocking `libvchan_write()`
  (`libvchan_set_blocking(false)` around the write; the daemon's vchan is blocking, as `libvchan_client_init()`
  sets it up). libxenvchan then asks for the event only if the data does not fit (`fast_get_buffer_space()`), and
  re-reads the free space after asking.
- As before: only what fits is written, the rest stays queued in order in the double buffer, and the daemon never
  waits for the agent in `write_data()`.
- `write_data()` returns early when nothing is queued, and no longer passes NULL to `double_buffer_append()`
  (`memcpy()` from NULL is undefined; UBSan reports it in the current flush path).
- The socket backend has no `libvchan_set_blocking()`, and its `libvchan_buffer_space()` has no side effects, so it
  keeps the old logic. `gui-daemon/Makefile` now defines `BACKEND_VMM_<backend>` (default `xen`: without
  `BACKEND_VMM` the build uses `vchan.pc`, which only the Xen backend installs), like `shmoverride/Makefile`.

## Behaviour change (please review)

If the agent closes the vchan while the daemon has queued data **and the ring has room**, `qubes-guid` used to exit
(`exit(0)`) inside `write_data()`. Now it keeps the data and returns; the poll path of
`wait_for_vchan_or_argfd_once()` then calls `vchan_at_eof` (`restart_guid`), as it already did when the ring was
full and in every other end-of-vchan case. With a full ring nothing changes. (A first version of this change exited
in that case too; the unit test covers both cases.)

## Why it is safe

- dom0 transport only. What the daemon reads from the agent, how it is framed, parsed and validated, does not
  change. No new mapping, no new privilege.
- The agent signals dom0 less often. When dom0 does need the signal (data queued for room in the ring), it is still
  requested, and libxenvchan re-reads the free space after requesting it. This race-freedom rests on reading
  `fast_get_buffer_space()` (Xen `tools/libs/vchan/io.c`); a single-threaded model cannot show it.
- A malicious agent gains nothing: it can still only refuse to read (the 10 MB `BUFFER_SIZE_MAX` exit is unchanged)
  or close the vchan (restart). The previous code did a blocking write after a separate free-space query, which the
  agent could make wait by moving the ring index in between; the new code cannot block there.
- The 1 s poll timeout is unchanged.

## Evidence, with its tier

- **Source reading**: libxenvchan (`libxenvchan_buffer_space()`, `fast_get_buffer_space()`, `do_recv()`).
- **Nested test lab, from the review of the problem (not of this change)**: `qubes-guid` woke up 235 times/s during
  100 mouse motion events/s; how many of those wakeups come from these events was not measured.
- **Unit test, single-threaded model** (`make -C gui-common check`): the real `txrx-vchan.c` and
  `double-buffer.c` against a model of the daemon→agent ring, once for each backend.
  - Xen model, agent keeping up, 1000 messages: before, 3000 event requests (3 per message) and 1000 events from
    the agent (1 per message); after, none.
  - 64-byte ring, 3 seeds × 20000 random steps: the agent receives exactly the bytes written, in order; the daemon
    never blocks in `write_data()`; data is never queued without a requested or pending event. Passes before and
    after. In a permanently full ring both versions need about the same number of events.
  - Agent closes the vchan with a full ring: `vchan_at_eof` is called (before and after).
  - Agent closes the vchan with room, then a new message: before, the process exits; after, `vchan_at_eof`.
  - Built with `-Wall -Wextra -Werror -Werror=missing-prototypes -fsanitize=address,undefined`.
- **Compile only**: with the daemon's own Makefile rules (`-Wall -Wextra -Werror ...`), `txrx-vchan.o`,
  `double-buffer.o` and `trayicon.o` build against the real qubes-core-vchan-xen headers (`BACKEND_VMM` unset or
  `xen`) and the real qubes-core-vchan-socket headers (`socket`, upstream `e1da6da`, still without
  `libvchan_set_blocking()`). `libvchan_set_blocking()` exists in qubes-core-vchan-xen since 4.1.x.

## Possible split

The end-of-vchan change is needed by the write change. The NULL `memcpy()` fix and the Makefile define could be
separate commits if preferred.

## Before leaving draft

- [ ] Link and run `qubes-guid` with this change on Xen (dom0), with normal input.
- [ ] Paste a clipboard larger than the ring into a qube.
- [ ] Restart the GUI agent while the ring is full, and while it has room: expect `restart_guid`, not an exit.
- [ ] Pause and unpause a qube while it has windows.
- [ ] Count `qubes-guid` wakeups per input event before and after, on real hardware.
