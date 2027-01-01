#!/usr/bin/env python3
"""Non-object item tables + the context-tag table + item descriptions (tools/pack/ids.py Db over staging/data/):

tags.bin  "STG1" (ids.py Bin frame): u16 count | count x str tag. Sorted (strcmp), lowercase; a tag's id is its
          index. Contents: ids.Db.tag_table(). objects.bin and items.bin store tag ids into this table.

items.bin "SIT1" (Bin frame; str = u32 pool offset, 0xFFFFFFFF null):
  u16 ntex | ntex x str texture ("TileSheets/Craftables", ...; '/'-separated Content path)
  u16 ntagref | ntagref x u16 tag id
  then eight tables, each u16 count + count records, records sorted by id:
  common head (every kind):
    u16 id         Item.id (ids.py: numeric keys as-is, string keys 0x8000+k; tools: TOOL_* class)
    str display    English display name     | str name  internal name (tools: the Data/Tools key)
    str key        data key when not numeric (null otherwise)
    i32 price      BigCraftables Price / Boots field 2 / Furniture field 5 / Tools SalePrice; -1 = none (weapons,
                   hats: their sell price is computed by MeleeWeapon/Hat code, not data)
    i16 category   ParsedItemData.Category (-9 BC, -98 weapon (-99 scythes), -97 boots, -95 hat, -24 furniture, -99 tool)
    i16 sprite     sprite index in the texture | u8 tex  index into the textures
    u16 tag_off, u8 tag_n    base context tags (as objects.bin)  | u16 order  index in data entry order
  BigCraftables (IT_BIGCRAFT): head + u8 Fragility + u8 CanBePlacedOutdoors + u8 CanBePlacedIndoors + u8 IsLamp
  Shirts (IT_SHIRT), pants (IT_PANTS), after the tools: head only (sprite, sleeves and colours: look.bin)
  Weapons (IT_WEAPON): head + i16 MinDamage, i16 MaxDamage, f32 Knockback, i16 Speed, i16 Precision, i16 Defense,
                   u8 Type (0 stab sword, 1 dagger, 2 club, 3 slash sword, 4 slingshot), i16 MineBaseLevel,
                   i16 MineMinLevel, i16 AreaOfEffect, f32 CritChance, f32 CritMultiplier, u8 CanBeLostOnDeath
  Boots (IT_BOOTS): head + i16 defense (field 3) + i16 immunity (field 4) + i16 color index (field 5)
  Hats (IT_HAT): head + u8 show real hair (field 2: 0 false, 1 true, 2 "hide") + u8 skip hairstyle offset (field 3)
  Furniture (IT_FURNITURE): head + u8 type (Furniture.getTypeNumberFromName) + i8 sheet w + i8 sheet h (field 2,
                   -1 = type default) + i8 bbox w + i8 bbox h (field 3) + u8 rotations + u8 placement (resolved
                   Furniture.placementRestriction: 0 indoors, 1 outdoors, 2 both) + u8 off-limits-for-random-sale
  Tools (IT_TOOL; sorted by (id, level)): head + i8 UpgradeLevel (raw, -1 for MilkPail/Shears/...) + i8
                   AttachmentSlots + str ClassName + i16 SpriteIndex (in-hand) + i16 MenuSpriteIndex
                   + str ConventionalUpgradeFrom ("(T)Axe" or null) + u8 CanBeLostOnDeath
                   + u16 nUpgradeFrom + {str Condition, i32 Price, str RequireToolId, str TradeItemId, i32 TradeItemAmount}

itemtext.bin "SIX1" (NOT resident: items.c reads entries on demand): char[4] magic | u16 count |
          count x {u8 kind, u16 key, u32 offset, u16 len} sorted by (kind, key) | UTF-8 text (no NULs).
          key = Item.id, except tools: TOOL_* << 4 | (UpgradeLevel + 1). Text = English description
          (TokenParser static tokens resolved; furniture: Furniture.loadDescription's placement string).

usage: pack_items.py staging_dir out_dir
"""
import struct, sys
from pathlib import Path
import ids


def tool_key(r):
    return r['id'] << 4 | (r['raw']['UpgradeLevel'] + 1)


def pack_items(staging, out_dir, db=None):
    db = db or ids.Db(staging)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    table = db.tag_table()
    tb = ids.Bin('STG1').u16(len(table))
    for t in table:
        tb.str(t)
    (out / 'tags.bin').write_bytes(tb.bytes())

    tid = {t: i for i, t in enumerate(table)}
    kinds = [ids.IT_BIGCRAFT, ids.IT_WEAPON, ids.IT_BOOTS, ids.IT_HAT, ids.IT_FURNITURE, ids.IT_TOOL, ids.IT_SHIRT, ids.IT_PANTS]
    texs = sorted({r['texture'] for k in kinds for r in db.rows(k)})
    b = ids.Bin('SIT1').u16(len(texs))
    for t in texs:
        b.str(t)
    tagrefs, slices = [], {}
    for k in kinds:
        for r in db.rows(k):
            t = [tid[x] for x in r['tags'] if x in tid]
            slices[k, r['sid']] = (len(tagrefs), len(t))
            tagrefs += t
    if len(tagrefs) >= 0xFFFF:
        raise ValueError('items.bin tag refs overflow')
    b.u16(len(tagrefs))
    for x in tagrefs:
        b.u16(x)
    for k in kinds:
        rows = sorted(db.rows(k), key=lambda r: (r['id'], r['raw']['UpgradeLevel']) if k == ids.IT_TOOL else r['id'])
        keys = [(r['id'], r['raw']['UpgradeLevel']) if k == ids.IT_TOOL else r['id'] for r in rows]
        if len(set(keys)) != len(keys):
            raise ValueError(f'kind {k}: duplicate id')
        b.u16(len(rows))
        for r in rows:
            off, n = slices[k, r['sid']]
            b.u16(r['id']).str(r['display']).str(r['name']).str(None if r['sid'].isdigit() else r['sid'])
            b.i32(r['price']).i16(r['category']).i16(r['sprite']).u8(texs.index(r['texture'])).u16(off).u8(n).u16(r['order'])
            o = r['raw']
            if k == ids.IT_BIGCRAFT:
                b.u8(o['Fragility']).bool(o['CanBePlacedOutdoors']).bool(o['CanBePlacedIndoors']).bool(o['IsLamp'])
            elif k == ids.IT_WEAPON:
                b.i16(o['MinDamage']).i16(o['MaxDamage']).f32(o['Knockback']).i16(o['Speed']).i16(o['Precision'])
                b.i16(o['Defense']).u8(o['Type']).i16(o['MineBaseLevel']).i16(o['MineMinLevel']).i16(o['AreaOfEffect'])
                b.f32(o['CritChance']).f32(o['CritMultiplier']).bool(o['CanBeLostOnDeath'])
                if o['Projectiles']:
                    raise ValueError(f'weapon {r["sid"]}: Projectiles not packed')
            elif k == ids.IT_BOOTS:
                f = o.split('/')
                b.i16(int(f[3])).i16(int(f[4])).i16(int(f[5]))
            elif k == ids.IT_HAT:
                f = o.split('/')
                b.u8({'false': 0, 'true': 1, 'hide': 2}[f[2].lower()]).bool(f[3].lower() == 'true')
            elif k == ids.IT_FURNITURE:
                b.u8(r['ftype']).i8(r['sheet_size'][0]).i8(r['sheet_size'][1]).i8(r['bbox'][0]).i8(r['bbox'][1])
                b.u8(r['rotations']).u8(r['placement']).bool(r['off_limits'])
            elif k in (ids.IT_SHIRT, ids.IT_PANTS):
                pass   # look.bin has the rest
            else:
                b.i8(o['UpgradeLevel']).i8(o['AttachmentSlots']).str(o['ClassName']).i16(o['SpriteIndex'])
                b.i16(o['MenuSpriteIndex']).str(o['ConventionalUpgradeFrom']).bool(o['CanBeLostOnDeath'])
                if o['SetProperties'] or o['ModData']:
                    raise ValueError(f'tool {r["sid"]}: SetProperties/ModData not packed')
                ups = o['UpgradeFrom'] or []
                b.u16(len(ups))
                for u in ups:
                    b.str(u['Condition']).i32(u['Price']).str(u['RequireToolId']).str(u['TradeItemId']).i32(u['TradeItemAmount'])
    (out / 'items.bin').write_bytes(b.bytes())

    # descriptions (every kind incl. objects), on demand
    ent = []
    for k in ids.Db.ITEM_KINDS:
        for r in db.rows(k):
            ent.append((k, tool_key(r) if k == ids.IT_TOOL else r['id'], (r['desc'] or '').encode('utf-8')))
    ent.sort(key=lambda e: e[:2])
    if len({e[:2] for e in ent}) != len(ent):
        raise ValueError('itemtext: duplicate key')
    head = b'SIX1' + struct.pack('<H', len(ent))
    blob, idx = bytearray(), bytearray()
    base = len(head) + 9 * len(ent)
    for k, key, t in ent:
        if b'\0' in t or len(t) > 0xFFFF:
            raise ValueError(f'itemtext {k}:{key}')
        idx += struct.pack('<BHIH', k, key, base + len(blob), len(t))
        blob += t
    (out / 'itemtext.bin').write_bytes(head + bytes(idx) + bytes(blob))
    return [out / 'tags.bin', out / 'items.bin', out / 'itemtext.bin']


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    for p in pack_items(sys.argv[1], sys.argv[2]):
        print(p)
