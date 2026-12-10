#!/usr/bin/python3
# usage: d0shot.py QUBE OUTDIR   (dom0, as the desktop user)
# PNG screenshots without extra tools (python3-xlib GetImage + zlib): the whole dom0 screen and every
# viewable dom0 window that belongs to QUBE.
import os
import struct
import sys
import zlib

from Xlib import X, display

qube, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
d = display.Display()
vmname = d.intern_atom('_QUBES_VMNAME')


def write_png(path, width, height, data):
    if len(data) < width * height * 4:
        raise ValueError('only 32 bits per pixel images are supported')
    rows = bytearray()
    stride = width * 4
    for y in range(height):
        row = data[y * stride:(y + 1) * stride]
        rgb = bytearray(width * 3)
        rgb[0::3] = row[2::4]
        rgb[1::3] = row[1::4]
        rgb[2::3] = row[0::4]
        rows += b'\0' + rgb

    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body) & 0xffffffff)

    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(bytes(rows), 6)) + chunk(b'IEND', b''))


def shoot(w, name):
    g = w.get_geometry()
    img = w.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xffffffff)
    path = os.path.join(out, name)
    write_png(path, g.width, g.height, img.data)
    print('SHOT %s %dx%d' % (path, g.width, g.height), flush=True)


def walk(w):
    try:
        p = w.get_full_property(vmname, X.AnyPropertyType)
        if p is not None and bytes(p.value).decode(errors='replace') == qube \
                and w.get_attributes().map_state == X.IsViewable:
            shoot(w, 'window-0x%x.png' % w.id)
        for c in w.query_tree().children:
            walk(c)
    except Exception as e:
        print('SHOT error for 0x%x: %r' % (w.id, e), flush=True)


root = d.screen().root
shoot(root, 'screen.png')
walk(root)
