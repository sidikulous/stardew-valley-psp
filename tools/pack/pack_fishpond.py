#!/usr/bin/env python3
"""Data/FishPondData (StardewValley.GameData.FishPonds) -> fishpond.bin, read by src/game/fishing/fishpond.c.

fishpond.bin "FPD1" (ids.py Bin frame):
  u16 n, then per entry in data order:
    str Id, strs RequiredTags, i32 Precedence, i32 MaxPopulation, i32 SpawnTime, f32 BaseMinProduceChance, f32 BaseMaxProduceChance
    u8 n + {u8 r g b, u8 CopyFromInput, i32 MinPopulation, i32 MinUnlockedPopulationGate, str Condition} WaterColor
    u16 n + {i32 RequiredPopulation, f32 Chance, i32 Precedence, spawn} ProducedItems
    u8 n (255 = null) + {u8 population, strs "id", "id count" or "id min max"} PopulationGates
usage: pack_fishpond.py [staging_dir] [assets_dir]
"""
import os, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db   # noqa: E402


def pack(stg, out):
    stg, out = Path(stg), Path(out)
    db = Db(stg)
    data = db.data('Data/FishPondData')
    b = Bin('FPD1')
    b.u16(len(data))
    for d in data:
        assert not d.get('CustomFields'), d['Id']
        b.str(d['Id']).strs(d['RequiredTags']).i32(d['Precedence']).i32(d['MaxPopulation']).i32(d['SpawnTime'])
        b.f32(d['BaseMinProduceChance']).f32(d['BaseMaxProduceChance'])
        water = d.get('WaterColor') or []
        b.u8(len(water))
        for w in water:
            copy = w['Color'].lower() == 'copyfrominput'
            rgb = (0, 0, 0) if copy else tuple(map(int, w['Color'].split()))
            assert len(rgb) == 3, w
            for c in rgb:
                b.u8(c)
            b.bool(copy).i32(w['MinPopulation']).i32(w['MinUnlockedPopulationGate']).str(w.get('Condition'))
        items = d.get('ProducedItems') or []
        b.u16(len(items))
        for p in items:
            b.i32(p['RequiredPopulation']).f32(p['Chance']).i32(p['Precedence']).spawn(p, db)
        gates = d.get('PopulationGates')
        b.u8(255 if gates is None else len(gates))
        for k, v in (gates or {}).items():
            for s in v:
                assert db.resolve(s.split()[0]), s
            b.u8(int(k)).strs(v)
    out.mkdir(parents=True, exist_ok=True)
    p = out / 'fishpond.bin'
    p.write_bytes(b.bytes())
    return [p]


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    print(len(pack(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')), 'files')
