#!/usr/bin/python3
"""ELF helper of the guid kit (python3 standard library only; runs in dom0 and in the build container).

  elfinfo.py symoff FILE SYMBOL...   print "SYMBOL 0xOFFSET" for each function symbol (.dynsym or .symtab):
                                     the file offset that /sys/kernel/tracing/uprobe_events expects.
                                     Exit status 1 if a symbol is missing.
  elfinfo.py loaddiff A B            compare what the kernel maps from A and B (program headers and the bytes of
                                     every PT_LOAD segment) and name the section of each differing byte range
"""
import struct
import sys

PT_LOAD = 1
SHT_SYMTAB = 2
SHT_DYNSYM = 11
STT_FUNC = 2
STT_GNU_IFUNC = 10


def parse(path):
    with open(path, 'rb') as f:
        data = f.read()
    if data[:4] != b'\x7fELF' or data[4] != 2 or data[5] != 1:
        sys.exit('%s: not a little-endian ELF64 file' % path)
    e_phoff, e_shoff = struct.unpack_from('<QQ', data, 32)
    e_phentsize, e_phnum, e_shentsize, e_shnum = struct.unpack_from('<HHHH', data, 54)
    phdrs = [struct.unpack_from('<IIQQQQQQ', data, e_phoff + i * e_phentsize) for i in range(e_phnum)]
    shdrs = [struct.unpack_from('<IIQQQQIIQQ', data, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    return data, phdrs, shdrs


def section_names(data, shdrs):
    shstrndx = struct.unpack_from('<H', data, 62)[0]
    stroff = shdrs[shstrndx][4]
    return [(data[stroff + sh[0]:data.index(b'\0', stroff + sh[0])].decode(), sh[4], sh[5], sh[1]) for sh in shdrs]


def where(names, off):
    if off < 64:
        return 'ELF header'
    for name, s_off, s_size, s_type in names:
        if s_type != 8 and s_off <= off < s_off + s_size:
            return name
    return 'no section'


def loaddiff(path_a, path_b):
    da, pa, sa = parse(path_a)
    db, pb, _sb = parse(path_b)
    if pa != pb:
        print('LOADDIFF program headers differ')
        return 1
    names = section_names(da, sa)
    ranges = []
    for p_type, _flags, p_offset, _vaddr, _paddr, p_filesz, _memsz, _align in pa:
        if p_type != PT_LOAD:
            continue
        start = None
        for off in range(p_offset, p_offset + p_filesz):
            if da[off] != db[off]:
                if start is None:
                    start = off
            elif start is not None:
                ranges.append((start, off))
                start = None
        if start is not None:
            ranges.append((start, p_offset + p_filesz))
    loaded = sum(p[5] for p in pa if p[0] == PT_LOAD)
    if not ranges:
        print('LOADDIFF none: program headers and all %d loaded bytes identical' % loaded)
        return 0
    print('LOADDIFF program headers identical; %d of %d loaded bytes differ, in %d range(s): %s' % (
        sum(e - s for s, e in ranges), loaded, len(ranges),
        '; '.join('0x%x-0x%x (%s)' % (s, e, where(names, s)) for s, e in ranges)))
    return 0


def functions(data, shdrs):
    found = {}
    for sh in shdrs:
        if sh[1] not in (SHT_SYMTAB, SHT_DYNSYM) or sh[9] == 0:
            continue
        stroff = shdrs[sh[6]][4]
        for i in range(sh[5] // sh[9]):
            st_name, st_info, _other, st_shndx, st_value, _size = struct.unpack_from('<IBBHQQ', data,
                                                                                     sh[4] + i * sh[9])
            if st_shndx == 0 or (st_info & 0xf) not in (STT_FUNC, STT_GNU_IFUNC):
                continue
            name = data[stroff + st_name:data.index(b'\0', stroff + st_name)].decode()
            found.setdefault(name, st_value)
    return found


def file_offset(phdrs, vaddr):
    for p_type, _flags, p_offset, p_vaddr, _paddr, p_filesz, _memsz, _align in phdrs:
        if p_type == PT_LOAD and p_vaddr <= vaddr < p_vaddr + p_filesz:
            return vaddr - p_vaddr + p_offset
    return None


def main():
    if len(sys.argv) == 4 and sys.argv[1] == 'loaddiff':
        sys.exit(loaddiff(sys.argv[2], sys.argv[3]))
    if len(sys.argv) < 4 or sys.argv[1] != 'symoff':
        sys.exit(__doc__)
    data, phdrs, shdrs = parse(sys.argv[2])
    funcs = functions(data, shdrs)
    missing = 0
    for sym in sys.argv[3:]:
        off = file_offset(phdrs, funcs[sym]) if sym in funcs else None
        if off is None:
            print('%s MISSING' % sym)
            missing += 1
        else:
            print('%s 0x%x' % (sym, off))
    sys.exit(1 if missing else 0)


if __name__ == '__main__':
    main()
