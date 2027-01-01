#!/usr/bin/env python3
"""Data/GarbageCans -> assets/garbage.bin (src/game/world/rummage.c). Frame: ids.py Bin "SGC1".

  f32 DefaultBaseChance | list BeforeAll | u8 ncans x { str id; f32 BaseChance; list Items } | list AfterAll
  list = u8 n x { spawn; u8 IgnoreBaseChance, IsMegaSuccess, IsDoubleMegaSuccess, AddToInventoryDirectly, CreateMultipleDebris }
usage: pack_garbage.py staging_dir out_dir"""
import os, sys
from ids import Bin, Db


def pack_garbage(db, out):
    d = db.data('Data/GarbageCans')
    b = Bin('SGC1')

    def items(lst):
        b.u8(len(lst or []))
        for i in lst or []:
            b.spawn(i, db)
            for k in ('IgnoreBaseChance', 'IsMegaSuccess', 'IsDoubleMegaSuccess', 'AddToInventoryDirectly', 'CreateMultipleDebris'):
                b.bool(i[k])

    b.f32(d['DefaultBaseChance'])
    items(d['BeforeAll'])
    b.u8(len(d['GarbageCans']))
    for k, v in d['GarbageCans'].items():
        b.str(k).f32(v['BaseChance'])
        items(v['Items'])
    items(d['AfterAll'])
    p = os.path.join(out, 'garbage.bin')
    with open(p, 'wb') as f:
        f.write(b.bytes())
    return [p]


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    pack_garbage(Db(os.path.abspath(sys.argv[1])), sys.argv[2])
