#!/usr/bin/env python3
"""1.6 Data/Objects (+ Strings/Objects, Data/Machines, Data/Fish for tags) -> objects.bin "SOB2" + objects.ids.json

Frame (tools/pack/ids.py Bin, src/game/core/datafile.h): char[4] "SOB2" | u32 pool_off | u32 pool_len | body | pool.
"str" = u32 pool offset (UTF-8, NUL-terminated), 0xFFFFFFFF = null. Little-endian, unpadded, read byte-wise.
Body:
  u16 count | u16 ntagref | u16 nbuff | u16 ngeode | u16 nart | u16 ntype
  count records, sorted by id (unique):
    u16 id          Item.id: numeric keys as-is, string keys 0x8000+k (ids.py; objects.ids.json)
    i16 category    raw "Category" (rings: 0 + Type "Ring"; obj_category() applies the -96 rule)
    i32 price       "Price" (base sell price)
    i16 edibility   "Edibility" (-300 inedible)
    u16 sprite      "SpriteIndex"     | u8 sheet  0 Maps/springobjects (Texture null), 1 TileSheets/Objects_2
    str display     display name ([LocalizedText] resolved)
    str name        internal "Name"   | str key  data key for string ids (null for numeric keys)
    u8  type        index into the type strings ("Basic", "Seeds", ...)
    u16 flags       OBJF_* (objects.h): IsDrink, CanBeGivenAsGift, CanBeTrashed, ColorOverlayFromNextIndex,
                    GeodeDropsDefaultItems, ExcludeFromFishing/Shipping/RandomSale
    u16 tag_off, u8 tag_n     slice of the tag-ref array: the object's base context tags as tags.bin ids,
                              minus the per-item ones items.c derives (id_*, item_<name>) unless data mentions them
    u16 buff_off, u8 buff_n   slice of buffs | u16 geode_off, u8 geode_n  slice of geode drops
    u16 art_off, u8 art_n     slice of artifact spot chances | u16 order  index in Data/Objects entry order
  ntagref x u16 tag id
  nbuff  x ObjectBuffData: str Id, str BuffId, str IconTexture, i32 IconSpriteIndex, i32 Duration (game minutes),
           u8 IsDebuff, str GlowColor, f32 x 18 CustomAttributes in BuffAttributesData order (CombatLevel,
           FarmingLevel, FishingLevel, MiningLevel, LuckLevel, ForagingLevel, MaxStamina, MagneticRadius, Speed,
           Defense, Attack, AttackMultiplier, Immunity, KnockbackMultiplier, WeaponSpeedMultiplier,
           CriticalChanceMultiplier, CriticalPowerMultiplier, WeaponPrecisionMultiplier); all 0 when null
  ngeode x ObjectGeodeDropData: spawn (ids.py Bin.spawn) + f64 Chance + str SetFlagOnPickup + i32 Precedence
  nart   x str location + f32 chance (ArtifactSpotChances, data order)
  ntype  x str type
Descriptions are not here (itemtext.bin, pack_items.py) so they stay off the heap.

usage: pack_objects.py objects.json strings_objects.json out_dir [crops.ids.json]
  objects.json must sit in <staging>/data/ (the rest of the staging tree is read via ids.Db).
"""
import json, sys
from pathlib import Path
import ids

ATTRS = ['CombatLevel', 'FarmingLevel', 'FishingLevel', 'MiningLevel', 'LuckLevel', 'ForagingLevel', 'MaxStamina',
         'MagneticRadius', 'Speed', 'Defense', 'Attack', 'AttackMultiplier', 'Immunity', 'KnockbackMultiplier',
         'WeaponSpeedMultiplier', 'CriticalChanceMultiplier', 'CriticalPowerMultiplier', 'WeaponPrecisionMultiplier']
SHEETS = {'Maps/springobjects': 0, 'TileSheets/Objects_2': 1}
FLAGS = [('IsDrink', 1), ('CanBeGivenAsGift', 2), ('CanBeTrashed', 4), ('ColorOverlayFromNextIndex', 8),
         ('GeodeDropsDefaultItems', 16), ('ExcludeFromFishingCollection', 32), ('ExcludeFromShippingCollection', 64),
         ('ExcludeFromRandomSale', 128)]


def pack_objects(objects_json, strings_json, out_dir, fixed=None, db=None):
    db = db or ids.Db(Path(objects_json).resolve().parents[1])
    idmap = db.idmap(ids.IT_OBJECT)
    for k, v in (fixed or {}).items():
        if idmap.get(k) != v:
            raise ValueError(f'crop string id {k}: crops.ids.json {v} != ids.py {idmap.get(k)}')
    table = {t: i for i, t in enumerate(db.tag_table())}
    rows = sorted(db.rows(ids.IT_OBJECT), key=lambda r: r['id'])
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('duplicate object id')
    types = sorted({r['type'] for r in rows})
    b = ids.Bin('SOB2')
    tagrefs, buffs, geodes, arts = [], [], [], []
    recs = []
    for r in rows:
        o = r['raw']
        t = [table[x] for x in r['tags'] if x in table]
        recs.append((r, len(tagrefs), t, len(buffs), o['Buffs'] or [], len(geodes), o['GeodeDrops'] or [],
                     len(arts), list((o['ArtifactSpotChances'] or {}).items())))
        tagrefs += t; buffs += o['Buffs'] or []; geodes += o['GeodeDrops'] or []
        arts += list((o['ArtifactSpotChances'] or {}).items())
    for n in (len(tagrefs), len(buffs), len(geodes), len(arts)):
        if n >= 0xFFFF: raise ValueError('objects.bin section overflow')
    b.u16(len(rows)).u16(len(tagrefs)).u16(len(buffs)).u16(len(geodes)).u16(len(arts)).u16(len(types))
    for r, toff, t, boff, bl, goff, gl, aoff, al in recs:
        o = r['raw']
        if r['texture'] not in SHEETS:
            raise ValueError(f'object {r["sid"]}: texture {r["texture"]}')
        flags = sum(bit for f, bit in FLAGS if o[f])
        b.u16(r['id']).i16(o['Category']).i32(o['Price']).i16(o['Edibility']).u16(o['SpriteIndex'])
        b.u8(SHEETS[r['texture']]).str(r['display']).str(r['name']).str(None if r['sid'].isdigit() else r['sid'])
        b.u8(types.index(r['type'])).u16(flags).u16(toff).u8(len(t)).u16(boff).u8(len(bl)).u16(goff).u8(len(gl))
        b.u16(aoff).u8(len(al)).u16(r['order'])
    for x in tagrefs:
        b.u16(x)
    for f in buffs:
        b.str(f['Id']).str(f['BuffId']).str(f['IconTexture']).i32(f['IconSpriteIndex']).i32(f['Duration'])
        b.bool(f['IsDebuff']).str(f['GlowColor'])
        ca = f.get('CustomAttributes') or {}
        for a in ATTRS:
            b.f32(ca.get(a, 0) or 0)
    for g in geodes:
        b.spawn(g, db).f64(g['Chance']).str(g['SetFlagOnPickup']).i32(g['Precedence'])
    for loc, ch in arts:
        b.str(loc).f32(ch)
    for t in types:
        b.str(t)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / 'objects.bin').write_bytes(b.bytes())
    (out / 'objects.ids.json').write_text(json.dumps({r['sid']: r['id'] for r in db.rows(ids.IT_OBJECT)
                                                      if not r['sid'].isdigit()}, indent=1))
    return [out / 'objects.bin', out / 'objects.ids.json']


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) not in (3, 4):
        sys.exit(__doc__)
    fixed = json.loads(Path(a[3]).read_text(encoding='utf-8')) if len(a) == 4 else None
    for p in pack_objects(a[0], a[1], a[2], fixed):
        print(p)
