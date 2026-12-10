#!/usr/bin/python3
"""usage: xq.py COMMAND ...     dom0 X helper of the guid kit (python3-xlib; run as the desktop user)

  find QUBE TITLE                    WIN line for the viewable dom0 window of QUBE whose title contains TITLE
  wait QUBE TITLE present|absent S   wait up to S seconds for that window to be viewable or gone (exit 1 on timeout)
  list QUBE                          every dom0 window that carries _QUBES_VMNAME=QUBE
  configure QUBE TITLE X Y W H       ask for a new position and size ('-' keeps a value), as xdotool windowsize does
  close QUBE TITLE                   send WM_DELETE_WINDOW, as the window manager's close button does
  activate QUBE TITLE                ask the window manager to focus the window (exit 1 if focus does not move)
  motion QUBE TITLE COUNT RATE       COUNT XTest pointer moves to distinct points inside the window, RATE per
                                     second (0 = as fast as the X server takes them); prints a SENT line
  keys QUBE TITLE COUNT RATE KEYSYM  COUNT XTest press+release pairs of KEYSYM, RATE pairs per second
  chord KEY+KEY+...                  XTest: press the keys in order, release them in reverse (Control_L+Shift_L+v)
  park                               move the pointer to the bottom-right pixel of the screen
  colours QUBE TITLE                 distinct colours and the most common one in what dom0 shows for the window
  tray QUBE                          tray icons of QUBE docked in dom0 (_XEMBED_INFO), with their colours
  rootcolours                        distinct colours of the whole screen on a 32-pixel grid
"""
import collections
import sys
import time

from Xlib import X, XK, display, error, protocol
from Xlib.ext import xtest

d = display.Display()
root = d.screen().root
A_VM = d.intern_atom('_QUBES_VMNAME')
A_NAMES = [d.intern_atom('_NET_WM_NAME'), d.intern_atom('WM_NAME')]
A_XEMBED = d.intern_atom('_XEMBED_INFO')


def text(value):
    return value.decode(errors='replace') if isinstance(value, (bytes, bytearray)) else str(value)


def title(w):
    for atom in A_NAMES:
        p = w.get_full_property(atom, X.AnyPropertyType)
        if p is not None and p.value:
            return text(p.value)
    return ''


def descendants(w):
    try:
        kids = w.query_tree().children
    except error.XError:
        return []
    out = []
    for c in kids:
        out.append(c)
        out.extend(descendants(c))
    return out


def info(w):
    g = w.get_geometry()
    a = w.get_attributes()
    pos = root.translate_coords(w, 0, 0)
    return {'id': w.id, 'title': title(w), 'x': pos.x, 'y': pos.y, 'w': g.width, 'h': g.height,
            'viewable': a.map_state == X.IsViewable, 'override_redirect': bool(a.override_redirect),
            'parent_is_root': w.query_tree().parent.id == root.id,
            'xembed': w.get_full_property(A_XEMBED, X.AnyPropertyType) is not None}


def qube_windows(qube):
    found = []
    for w in descendants(root):
        try:
            p = w.get_full_property(A_VM, X.AnyPropertyType)
            if p is not None and text(p.value) == qube:
                found.append((w, info(w)))
        except error.XError:
            continue
    return found


def find(qube, want):
    for w, i in qube_windows(qube):
        if want in i['title'] and i['viewable'] and not i['xembed']:
            return w, i
    return None, None


def need(qube, want):
    w, i = find(qube, want)
    if w is None:
        sys.exit('NOWIN qube=%s title~%s' % (qube, want))
    return w, i


def winline(i):
    return 'WIN 0x%x x=%d y=%d w=%d h=%d viewable=%d or=%d title=%s' % (
        i['id'], i['x'], i['y'], i['w'], i['h'], i['viewable'], i['override_redirect'], i['title'].replace(' ', '_'))


def colours(w, i, limit=600):
    img = w.get_image(0, 0, min(i['w'], limit), min(i['h'], limit), X.ZPixmap, 0xffffffff)
    c = collections.Counter('%02x%02x%02x' % (img.data[k + 2], img.data[k + 1], img.data[k])
                            for k in range(0, len(img.data), 4))
    top, n = c.most_common(1)[0]
    return len(c), top, n, sum(c.values())


def keycode(name):
    code = d.keysym_to_keycode(XK.string_to_keysym(name))
    if not code:
        sys.exit('no keycode for keysym %s' % name)
    return code


def pace(t0, k, rate):
    if rate > 0:
        delay = t0 + k / rate - time.monotonic()
        if delay > 0:
            time.sleep(delay)


def focus_is(w):
    f = d.get_input_focus().focus
    return isinstance(f, int) is False and (f.id == w.id or f.id in {c.id for c in descendants(w)})


def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == 'find':
        w, i = need(args[0], args[1])
        print(winline(i))
    elif cmd == 'wait':
        qube, want, mode, secs = args[0], args[1], args[2], float(args[3])
        end = time.monotonic() + secs
        while True:
            w, i = find(qube, want)
            if (w is not None) == (mode == 'present'):
                print(winline(i) if w is not None else 'GONE qube=%s title~%s' % (qube, want))
                return
            if time.monotonic() > end:
                sys.exit('TIMEOUT waiting %ss for %s window qube=%s title~%s' % (secs, mode, qube, want))
            time.sleep(0.1)
    elif cmd == 'list':
        for _w, i in qube_windows(args[0]):
            print(winline(i) + ' parent_is_root=%d xembed=%d' % (i['parent_is_root'], i['xembed']))
    elif cmd == 'configure':
        w, i = need(args[0], args[1])
        keys = ('x', 'y', 'width', 'height')
        w.configure(**{k: int(v) for k, v in zip(keys, args[2:6]) if v != '-'})
        d.sync()
        print('CONFIGURE-REQUESTED 0x%x %s' % (w.id, ' '.join(args[2:6])))
    elif cmd == 'close':
        w, i = need(args[0], args[1])
        ev = protocol.event.ClientMessage(window=w, client_type=d.intern_atom('WM_PROTOCOLS'),
                                          data=(32, [d.intern_atom('WM_DELETE_WINDOW'), X.CurrentTime, 0, 0, 0]))
        w.send_event(ev, event_mask=X.NoEventMask)
        d.sync()
        print('CLOSE-SENT 0x%x' % w.id)
    elif cmd == 'activate':
        w, i = need(args[0], args[1])
        ev = protocol.event.ClientMessage(window=w, client_type=d.intern_atom('_NET_ACTIVE_WINDOW'),
                                          data=(32, [2, X.CurrentTime, 0, 0, 0]))
        root.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        d.sync()
        end = time.monotonic() + 3
        while not focus_is(w):
            if time.monotonic() > end:
                sys.exit('NOFOCUS 0x%x' % w.id)
            time.sleep(0.05)
        print('FOCUSED 0x%x' % w.id)
    elif cmd == 'motion':
        w, i = need(args[0], args[1])
        count, rate = int(args[2]), float(args[3])
        cols, rows = max(1, i['w'] - 16), max(1, i['h'] - 16)
        t0 = time.monotonic()
        for k in range(count):
            pace(t0, k, rate)
            xtest.fake_input(d, X.MotionNotify, x=i['x'] + 8 + k % cols, y=i['y'] + 8 + (k // cols) % rows)
            if rate > 0 or k % 64 == 63:
                d.flush()
        d.sync()
        dt = time.monotonic() - t0
        print('SENT motion count=%d seconds=%.3f rate_asked=%g rate_done=%.1f window=0x%x area=%dx%d distinct=%d' % (
            count, dt, rate, count / dt if dt else 0, w.id, cols, rows, min(count, cols * rows)))
    elif cmd == 'keys':
        w, i = need(args[0], args[1])
        count, rate, code = int(args[2]), float(args[3]), keycode(args[4])
        t0 = time.monotonic()
        for k in range(count):
            pace(t0, k, rate)
            xtest.fake_input(d, X.KeyPress, code)
            xtest.fake_input(d, X.KeyRelease, code)
            d.flush()
        d.sync()
        dt = time.monotonic() - t0
        print('SENT keys count=%d seconds=%.3f keysym=%s window=0x%x focused=%d' % (count, dt, args[4], w.id, focus_is(w)))
    elif cmd == 'chord':
        codes = [keycode(k) for k in args[0].split('+')]
        for c in codes:
            xtest.fake_input(d, X.KeyPress, c)
        for c in reversed(codes):
            xtest.fake_input(d, X.KeyRelease, c)
        d.sync()
        print('SENT chord %s' % args[0])
    elif cmd == 'park':
        s = d.screen()
        xtest.fake_input(d, X.MotionNotify, x=s.width_in_pixels - 1, y=s.height_in_pixels - 1)
        d.sync()
        print('PARKED %d,%d' % (s.width_in_pixels - 1, s.height_in_pixels - 1))
    elif cmd == 'colours':
        w, i = need(args[0], args[1])
        n, top, cnt, total = colours(w, i)
        print('COLOURS 0x%x distinct=%d top=%s share=%.3f' % (w.id, n, top, cnt / total))
    elif cmd == 'tray':
        found = 0
        for w, i in qube_windows(args[0]):
            if i['xembed']:
                found += 1
                try:
                    n, top, cnt, total = colours(w, i)
                    cs = 'distinct=%d top=%s' % (n, top)
                except error.XError as e:
                    cs = 'colours=ERR:%s' % type(e).__name__
                print('TRAY 0x%x %dx%d viewable=%d parent_is_root=%d %s' % (
                    i['id'], i['w'], i['h'], i['viewable'], i['parent_is_root'], cs))
        if not found:
            sys.exit('NOTRAY qube=%s' % args[0])
    elif cmd == 'rootcolours':
        s = d.screen()
        cols = set()
        for y in range(0, s.height_in_pixels, 32):
            for x in range(0, s.width_in_pixels, 32):
                b = root.get_image(x, y, 1, 1, X.ZPixmap, 0xffffffff).data
                cols.add('%02x%02x%02x' % (b[2], b[1], b[0]))
        print('ROOTCOLOURS distinct=%d sample=%s' % (len(cols), ','.join(sorted(cols)[:8])))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    if len(sys.argv) < 2 or not d.has_extension('XTEST'):
        sys.exit(__doc__ if len(sys.argv) < 2 else 'the X server has no XTEST extension')
    main()
