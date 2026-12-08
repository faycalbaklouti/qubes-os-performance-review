#!/usr/bin/env python3
# Minimal libpulse client (ctypes) to hold one audio stream in a given state, like a browser does.
# Usage: pacork.py MODE SECONDS [RATE] [FORMAT]
#   MODE: corked   - playback stream connected with START_CORKED, never uncorked (paused media)
#         silence  - uncorked playback stream, zeros written whenever the server asks (muted call)
#         record   - uncorked record stream, data read and discarded (open microphone)
#   RATE default 48000, FORMAT default float32le (what Firefox/Chromium use with PipeWire)
import ctypes as C
import sys
import time

pa = C.CDLL('libpulse.so.0')
VP, CP, I, U32, SZ = C.c_void_p, C.c_char_p, C.c_int, C.c_uint32, C.c_size_t


class SampleSpec(C.Structure):
    _fields_ = [('format', I), ('rate', U32), ('channels', C.c_uint8)]


def fn(name, res, args):
    f = getattr(pa, name)
    f.restype = res
    f.argtypes = args
    return f


mainloop_new = fn('pa_mainloop_new', VP, [])
mainloop_get_api = fn('pa_mainloop_get_api', VP, [VP])
mainloop_iterate = fn('pa_mainloop_iterate', I, [VP, I, VP])
context_new = fn('pa_context_new', VP, [VP, CP])
context_connect = fn('pa_context_connect', I, [VP, CP, I, VP])
context_get_state = fn('pa_context_get_state', I, [VP])
stream_new = fn('pa_stream_new', VP, [VP, CP, C.POINTER(SampleSpec), VP])
connect_playback = fn('pa_stream_connect_playback', I, [VP, CP, VP, I, VP, VP])
connect_record = fn('pa_stream_connect_record', I, [VP, CP, VP, I])
stream_get_state = fn('pa_stream_get_state', I, [VP])
writable_size = fn('pa_stream_writable_size', SZ, [VP])
stream_write = fn('pa_stream_write', I, [VP, VP, SZ, VP, C.c_int64, I])
readable_size = fn('pa_stream_readable_size', SZ, [VP])
stream_peek = fn('pa_stream_peek', I, [VP, C.POINTER(VP), C.POINTER(SZ)])
stream_drop = fn('pa_stream_drop', I, [VP])

PA_SAMPLE_S16LE, PA_SAMPLE_FLOAT32LE = 3, 5
PA_STREAM_START_CORKED = 0x0001
PA_CONTEXT_READY, PA_STREAM_READY = 4, 2

mode, secs = sys.argv[1], float(sys.argv[2])
rate = int(sys.argv[3]) if len(sys.argv) > 3 else 48000
fmt = PA_SAMPLE_S16LE if (len(sys.argv) > 4 and sys.argv[4] == 's16le') else PA_SAMPLE_FLOAT32LE

ml = mainloop_new()
ctx = context_new(mainloop_get_api(ml), b'pb-audio-test')
if context_connect(ctx, None, 0, None) < 0:
    sys.exit('context_connect failed')
while context_get_state(ctx) != PA_CONTEXT_READY:
    if context_get_state(ctx) > PA_CONTEXT_READY or mainloop_iterate(ml, 1, None) < 0:
        sys.exit('context failed')
ss = SampleSpec(fmt, rate, 2)
st = stream_new(ctx, mode.encode(), C.byref(ss), None)
if mode == 'record':
    r = connect_record(st, None, None, 0)
else:
    r = connect_playback(st, None, None, PA_STREAM_START_CORKED if mode == 'corked' else 0, None, None)
if r < 0:
    sys.exit('stream connect failed')
zeros = C.create_string_buffer(1 << 20)
end = time.monotonic() + secs
written = read = 0
while time.monotonic() < end:
    if mainloop_iterate(ml, 1, None) < 0:
        break
    if stream_get_state(st) != PA_STREAM_READY:
        continue
    if mode == 'silence':
        n = min(writable_size(st), len(zeros))
        if n > 0:
            stream_write(st, zeros, n, None, 0, 0)
            written += n
    elif mode == 'record':
        while readable_size(st) > 0:
            p, n = VP(), SZ()
            stream_peek(st, C.byref(p), C.byref(n))
            if n.value == 0:
                break
            stream_drop(st)
            read += n.value
print(f'{mode}: done, written={written} read={read}')
