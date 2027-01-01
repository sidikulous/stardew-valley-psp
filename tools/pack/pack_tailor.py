#!/usr/bin/env python3
"""Data/TailoringRecipes (GameData.Crafting.TailorItemRecipe) -> tailor.bin, read by src/game/items/tailor.c, and the two benches.

tailor.bin "TLR1" (ids.py Bin frame):
  u16 n, then per recipe in data order (the first match wins):
    strs FirstItemTags, strs SecondItemTags (a list that is null or empty never matches), u8 SpendRightItem
    item CraftedItemId, item CraftedItemIdFeminine, u8 n + item[n] CraftedItemIds
    item = u8 kind (0: none), u16 id
tailoring.stx, dye_bench.stx: LooseSprites of those names as they are
usage: pack_tailor.py [staging_dir] [assets_dir]
"""
import os, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db   # noqa: E402

SHEETS = ('tailoring', 'dye_bench')


def pack(stg, out):
    stg, out = Path(stg), Path(out)
    db = Db(stg)
    data = db.data('Data/TailoringRecipes')
    b = Bin('TLR1')

    def item(qid):
        if qid is None:
            return b.u8(0).u16(0)
        r = db.resolve(qid)
        assert r, qid
        return b.u8(r[0]).u16(r[1])

    b.u16(len(data))
    for d in data:
        ids = d.get('CraftedItemIds') or []
        assert d.get('CraftedItemId') or ids or d.get('CraftedItemIdFeminine'), d['Id']
        spend = d.get('SpendRightItem')
        b.strs(d.get('FirstItemTags')).strs(d.get('SecondItemTags')).bool(spend is None or spend)
        item(d.get('CraftedItemId'))
        item(d.get('CraftedItemIdFeminine'))
        b.u8(len(ids))
        for q in ids:
            item(q)
    out.mkdir(parents=True, exist_ok=True)
    p = out / 'tailor.bin'
    p.write_bytes(b.bytes())
    written = [p]
    from pack_texture import pack_texture
    for name in SHEETS:
        written += pack_texture(stg / 'art/LooseSprites' / (name + '.png'), out)
    return written


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    print(len(pack(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')), 'files')
