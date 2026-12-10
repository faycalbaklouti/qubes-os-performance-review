#!/usr/bin/python3
# usage: d0visible.py QUBE TITLE-SUBSTRING   (dom0, as the desktop user)
# Finds the dom0 window of QUBE whose title contains TITLE-SUBSTRING and counts the distinct colours in
# what dom0 displays for it (the lab's e2echeck.py method); a blank or missing window shows 0 or 1.
import sys
import zlib

from Xlib import X, display

qube, want = sys.argv[1], sys.argv[2]
d = display.Display()
vmname = d.intern_atom('_QUBES_VMNAME')
names = [d.intern_atom('_NET_WM_NAME'), d.intern_atom('WM_NAME')]


def title(w):
    for atom in names:
        p = w.get_full_property(atom, X.AnyPropertyType)
        if p is not None and p.value:
            v = p.value
            return v.decode(errors='replace') if isinstance(v, bytes) else str(v)
    return ''


def walk(w):
    try:
        p = w.get_full_property(vmname, X.AnyPropertyType)
        if p is not None and bytes(p.value).decode(errors='replace') == qube and want in title(w):
            return w
        for c in w.query_tree().children:
            found = walk(c)
            if found is not None:
                return found
    except Exception:
        pass
    return None


w = walk(d.screen().root)
if w is None:
    print('VISIBLE window=none title=- colours=0')
    sys.exit(1)
g = w.get_geometry()
img = w.get_image(0, 0, min(g.width, 600), min(g.height, 400), X.ZPixmap, 0xffffffff)
colours = {img.data[i:i + 3] for i in range(0, len(img.data), 4)}
print('VISIBLE window=0x%x title=%s size=%dx%d colours=%d crc=%08x' % (
    w.id, title(w).replace(' ', '_'), g.width, g.height, len(colours), zlib.crc32(img.data) & 0xffffffff))
