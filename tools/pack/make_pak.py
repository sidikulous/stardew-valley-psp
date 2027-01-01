#!/usr/bin/env python3
"""make_pak.py: the files under assets/ in one, assets.pak (the format is in src/engine/pack.c). The music streams (*.mp3, *.adp) stay out:
the game reads several of them at once, for minutes, each through a handle of its own.

  python3 tools/pack/make_pak.py [ASSETS_DIR [OUT]]   writes OUT (assets.pak) unless it is newer than everything in ASSETS_DIR
  python3 tools/pack/make_pak.py --check ASSETS_DIR OUT   exit 1 unless OUT holds exactly those files
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'unpack'))
from replace import replace

SKIP = ('.mp3', '.adp')


def fnv(h, name):
    for c in name.encode():
        h = (h ^ c) * 16777619 & 0xffffffff
    return h


def keys(name):
    return fnv(2166136261, name), fnv(0x5bd1e995, name)


def files(root):
    r = []
    for d, _, fs in os.walk(root):
        r += [os.path.relpath(os.path.join(d, f), root).replace(os.sep, '/') for f in fs if not f.endswith(SKIP)]
    return sorted(r)


def fresh(root, out):
    if not os.path.exists(out):
        return False
    t = os.path.getmtime(out)
    return all(os.path.getmtime(os.path.join(d, x)) <= t for d, _, fs in os.walk(root) for x in ['.', *fs])


def make(root, out):
    names = files(root)
    if not names:
        sys.exit(f'{root}: nothing there, run ./setup.sh')
    at, table = 8 + 16 * len(names), {}
    for n in names:                             # in the order of their names: the pages of a sheet lie side by side
        size = os.path.getsize(f'{root}/{n}')
        step = 512 if size >= 4096 else 64
        at = (at + step - 1) // step * step
        if keys(n) in table:
            sys.exit(f'{n} and {table[keys(n)][0]} have the same hash: change a start value here and in pack.c')
        table[keys(n)] = (n, at, size)
        at += size
    with open(out + '.tmp', 'wb') as f:
        f.write(b'SPK1' + struct.pack('<I', len(names)))
        for k in sorted(table):
            f.write(struct.pack('<4I', *k, *table[k][1:]))
        for n, off, size in sorted(table.values(), key=lambda e: e[1]):
            f.write(bytes(off - f.tell()))
            with open(f'{root}/{n}', 'rb') as g:
                data = g.read()
            if len(data) != size:
                sys.exit(f'{n} changed while it was packed')
            f.write(data)
    replace(out + '.tmp', out)
    print(f'{out}: {len(names)} files, {os.path.getsize(out) >> 20} MB')


def check(root, out):
    with open(out, 'rb') as f:
        magic, n = struct.unpack('<4sI', f.read(8))
        table = {struct.unpack('<2I', e[:8]): struct.unpack('<2I', e[8:]) for e in (f.read(16) for _ in range(n))}
        names = files(root)
        if magic != b'SPK1' or n != len(names) or list(table) != sorted(table):
            sys.exit(f'{out}: bad head, {n} files for {len(names)}')
        for name in names:
            off, size = table.get(keys(name), (0, -1))
            f.seek(off)
            with open(f'{root}/{name}', 'rb') as g:
                if size < 0 or f.read(size) != g.read():
                    sys.exit(f'{out}: {name} is missing or differs')
    print(f'{out}: all {n} files are right')


def main(a):
    if a[:1] == ['--check']:
        return check(*a[1:3])
    root, out = (a + ['assets', 'assets.pak'][len(a):])[:2]
    if not fresh(root, out):
        make(root, out)


if __name__ == '__main__':
    main(sys.argv[1:])
