#!/usr/bin/env python3
"""Fish tanks (src/game/buildings/furn_store.c) -> assets/: AquariumFish.stx and aquarium.bin "AQU1":
  u8 cols (24 px cells a row of the sheet), u8 n tanks: u16 furniture id; u8 n, then per swimmer of Data/AquariumFish:
    u16 object id, u8 sprite, u8 type (TYPES), u8 speed (0 stands still, 1 usual, 2 smooth, 3 dart: Data/Fish),
    i8 hat x, y (-128 = wears none), 4 x (u8 n, u8 frames[8]): idle, dart start, dart hold, dart end
usage: pack_tank.py [staging_dir] [assets_dir]
"""
import os, struct, sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Db   # noqa: E402
from pack_texture import pack_texture   # noqa: E402

TYPES = ['fish', 'eel', 'cephalopod', 'float', 'ground', 'crawl', 'front_crawl', 'static']


def pack(staging, assets):
    stg, out = Path(staging), Path(assets)
    db = Db(stg)
    sheet = stg / 'art/LooseSprites/AquariumFish.png'
    tanks = [k for k, v in db.data('Data/Furniture').items() if v.split('/')[1] == 'fishtank']
    fish = db.data('Data/Fish')
    rows = db.data('Data/AquariumFish')
    b = b'AQU1' + struct.pack('<BB', Image.open(sheet).width // 24, len(tanks))
    for k in tanks:
        b += struct.pack('<H', db.resolve('(F)' + k)[1])
    b += struct.pack('<B', len(rows))
    for k, v in rows.items():
        f = v.split('/') + [''] * 8
        assert not f[6], k                       # a sheet of its own: no fish has one
        speed = 0
        if k in fish:
            d = fish[k].split('/')
            speed = 0 if d[1] == 'trap' else {'smooth': 2, 'dart': 3}.get(d[2], 1)
        hat = [int(n) for n in f[7].split()] if f[7] else [-128, -128]
        b += struct.pack('<HBBBbb', db.resolve('(O)' + k)[1], int(f[0]), TYPES.index(f[1]), speed, *hat)
        for a in f[2:6]:
            fr = [int(n) for n in a.split()]
            assert len(fr) <= 8, k
            b += struct.pack('<B8B', len(fr), *(fr + [0] * (8 - len(fr))))
    (out / 'aquarium.bin').write_bytes(b)
    return ['aquarium.bin'] + list(pack_texture(sheet, out, None))


if __name__ == '__main__':
    print(pack(*(sys.argv[1:] + ['tools/staging', 'assets'][len(sys.argv) - 1:])))
