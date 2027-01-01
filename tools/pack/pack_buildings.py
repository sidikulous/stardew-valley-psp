#!/usr/bin/env python3
"""Data/Buildings (StardewValley.GameData.Buildings) -> buildings.bin, read by src/game/buildings/building.c, plus each building's
sheet as bld_<texture stem>.stx (art("bld_Coop")) and the interior maps' first warp (Building.doAction warps to
warps[0] one tile up).

buildings.bin "SBL2" (ids.py Bin frame; text fields English with static tokens resolved; item_ref = str + u8 kind + u16 id):
  u16 n, then per building in data order:
    str key, str Name, str Description, str NameForGeneralType, str texture stem ("Coop" for Buildings\\Coop)
    u8 Size.x, Size.y, i16 SourceRect x y w h (empty -> the sheet's size), i16 SeasonOffset x y, i16 DrawOffset x y, f32 SortTileOffset
    str CollisionMap (trimmed rows joined by '\\n', each row trimmed; null if none)
    i8 HumanDoor x y, i8 AnimalDoor x y w h, f32 AnimalDoorOpenDuration, str AnimalDoorOpenSound,
    f32 AnimalDoorCloseDuration, str AnimalDoorCloseSound
    i32 BuildCost, u8 n + {item_ref ItemId, i32 Amount} BuildMaterials, i32 BuildDays, str Builder,
    str BuildingToUpgrade, str BuildCondition, u8 MagicalConstruction
    i32 MaxOccupants, i32 HayCapacity, str IndoorMap (lowercase .smp stem), str IndoorMapType, str NonInstancedIndoorLocation,
    strs ValidOccupantTypes, i16 interior warp x y (-1 -1 if none)
    u8 n + {item_ref ItemId, i8 x y, u8 Indestructible, u8 ClearTile} IndoorItems
    u8 n + {i8 Source x y, Destination x y, Size x y, str UnlessItemId} IndoorItemMoves
    u8 n + {i8 x y, str Action} ActionTiles, str DefaultAction
    u8 n + {str Name, str Value, str Layer, i8 x y w h} TileProperties
    u8 n + {i8 x y w h, u8 OnlyNeedsToBePassable} AdditionalPlacementTiles, u8 AdditionalTilePropertyRadius
    u8 n + {str Id, str texture stem, i16 src x y w h, f32 DrawPosition x y, f32 SortTileOffset, u8 DrawInBackground,
            i32 FrameCount, i32 FrameDuration, i32 FramesPerRow, i16 AnimalDoorOffset x y, str OnlyDrawIfChestHasContents} DrawLayers
    u8 n + {str Id, u8 Type, str Sound, str InvalidItemMessage, str InvalidItemMessageCondition, str InvalidCountMessage,
            str ChestFullMessage, f32 DisplayTile x y, f32 DisplayHeight} Chests
    u8 n + {str Id, strs RequiredTags, i32 RequiredCount, i32 MaxDailyConversions, str SourceChest, str DestinationChest,
            u16 n + spawn ProducedItems} ItemConversions
    u8 n + {str Id, str Name, str Description, str texture stem, str Condition, opt_i32 BuildDays, opt_i32 BuildCost,
            u8 has + (u8 n + materials) BuildMaterials, u8 ShowAsSeparateConstructionEntry, str its own ChimneyPosition} Skins
    u8 FadeWhenBehind, u8 DrawShadow, f32 UpgradeSignTile x y, f32 UpgradeSignHeight, u8 AllowAnimalPregnancy,
    u8 AllowsFlooringUnderneath, strs AddMailOnBuild, i16 BuildMenuDrawOffset x y, str BuildingType, str metadata
    ChimneyPosition (or null)
usage: pack_buildings.py [staging_dir] [assets_dir]
"""
import json, os, struct, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db   # noqa: E402

REGION = {(255, 0, 0, 255): 1, (0, 255, 0, 255): 2, (0, 0, 255, 255): 3}   # BuildingPainter.Apply: red, lime, blue


def stem(tex):
    return None if tex is None else tex.replace('\\', '/').split('/')[-1]


def mats(b, db, lst):
    lst = lst or []
    b.u8(len(lst))
    for m in lst:
        b.item_ref(m['ItemId'], db).i32(m['Amount'])


def first_warp(stg, indoor):
    if not indoor:
        return -1, -1
    p = Path(stg) / 'maps' / f'{indoor}.map.json'
    w = json.loads(p.read_text(encoding='utf-8'))['mapProps'].get('Warp', '').split()
    return (int(w[0]), int(w[1])) if len(w) >= 5 else (-1, -1)


def pack(stg, out):
    stg, out = Path(stg), Path(out)
    db = Db(stg)
    data = db.data('Data/Buildings')
    b = Bin('SBL2')
    b.u16(len(data))
    sheets = set()
    for key, d in data.items():
        t = lambda s: db.text(s) if s else s   # noqa: E731
        b.str(key).str(t(d['Name'])).str(t(d['Description'])).str(t(d.get('NameForGeneralType')))
        b.str(stem(d['Texture']))
        sheets.add(d['Texture'])
        r, so, do = dict(d['SourceRect']), d['SeasonOffset'], d['DrawOffset']
        if not r['width'] or not r['height']:   # getSourceRect: an empty rect is the texture's bounds
            from PIL import Image
            png = stg / 'art' / (d['Texture'].replace('\\', '/') + '.png')
            r['width'], r['height'] = Image.open(png).size
        b.u8(d['Size']['x']).u8(d['Size']['y']).i16(r['x']).i16(r['y']).i16(r['width']).i16(r['height'])
        b.i16(so['x']).i16(so['y']).i16(int(do['x'])).i16(int(do['y'])).f32(d['SortTileOffset'])
        cm = d.get('CollisionMap')
        b.str('\n'.join(row.strip() for row in cm.strip().split('\n')) if cm else None)
        hd, ad = d['HumanDoor'], d['AnimalDoor']
        b.i8(hd['x']).i8(hd['y']).i8(ad['x']).i8(ad['y']).i8(ad['width']).i8(ad['height'])
        b.f32(d['AnimalDoorOpenDuration']).str(d.get('AnimalDoorOpenSound'))
        b.f32(d['AnimalDoorCloseDuration']).str(d.get('AnimalDoorCloseSound'))
        b.i32(d['BuildCost'])
        mats(b, db, d.get('BuildMaterials'))
        b.i32(d['BuildDays']).str(d.get('Builder')).str(d.get('BuildingToUpgrade')).str(d.get('BuildCondition'))
        b.bool(d['MagicalConstruction'])
        im = d.get('IndoorMap')
        b.i32(d['MaxOccupants']).i32(d['HayCapacity']).str(im.lower() if im else None).str(d.get('IndoorMapType'))
        b.str(d.get('NonInstancedIndoorLocation')).strs(d.get('ValidOccupantTypes'))
        wx, wy = first_warp(stg, im)
        b.i16(wx).i16(wy)
        items = d.get('IndoorItems') or []
        b.u8(len(items))
        for it in items:
            b.item_ref(it['ItemId'], db).i8(it['Tile']['x']).i8(it['Tile']['y']).bool(it['Indestructible']).bool(it['ClearTile'])
        moves = d.get('IndoorItemMoves') or []
        b.u8(len(moves))
        for m in moves:
            b.i8(m['Source']['x']).i8(m['Source']['y']).i8(m['Destination']['x']).i8(m['Destination']['y'])
            b.i8(m['Size']['x']).i8(m['Size']['y']).str(m.get('UnlessItemId'))
        acts = d.get('ActionTiles') or []
        b.u8(len(acts))
        for a in acts:
            b.i8(a['Tile']['x']).i8(a['Tile']['y']).str(a['Action'])
        b.str(d.get('DefaultAction'))
        props = d.get('TileProperties') or []
        b.u8(len(props))
        for p in props:
            a = p['TileArea']
            b.str(p['Name']).str(p['Value']).str(p['Layer']).i8(a['x']).i8(a['y']).i8(a['width']).i8(a['height'])
        apt = d.get('AdditionalPlacementTiles') or []
        b.u8(len(apt))
        for p in apt:
            a = p['TileArea']
            b.i8(a['x']).i8(a['y']).i8(a['width']).i8(a['height']).bool(p['OnlyNeedsToBePassable'])
        b.u8(d['AdditionalTilePropertyRadius'])
        layers = d.get('DrawLayers') or []
        b.u8(len(layers))
        for l in layers:
            r, dp, ao = l['SourceRect'], l['DrawPosition'], l['AnimalDoorOffset']
            b.str(l['Id']).str(stem(l.get('Texture')))
            if l.get('Texture'):
                sheets.add(l['Texture'])
            b.i16(r['x']).i16(r['y']).i16(r['width']).i16(r['height']).f32(dp['x']).f32(dp['y']).f32(l['SortTileOffset'])
            b.bool(l['DrawInBackground']).i32(l['FrameCount']).i32(l['FrameDuration']).i32(l['FramesPerRow'])
            b.i16(ao['x']).i16(ao['y']).str(l.get('OnlyDrawIfChestHasContents'))
        chests = d.get('Chests') or []
        b.u8(len(chests))
        for c in chests:
            b.str(c['Id']).u8(c['Type']).str(c.get('Sound')).str(t(c.get('InvalidItemMessage')))
            b.str(c.get('InvalidItemMessageCondition')).str(t(c.get('InvalidCountMessage'))).str(t(c.get('ChestFullMessage')))
            b.f32(c['DisplayTile']['x']).f32(c['DisplayTile']['y']).f32(c['DisplayHeight'])
        conv = d.get('ItemConversions') or []
        b.u8(len(conv))
        for c in conv:
            b.str(c['Id']).strs(c['RequiredTags']).i32(c['RequiredCount']).i32(c['MaxDailyConversions'])
            b.str(c['SourceChest']).str(c['DestinationChest'])
            b.u16(len(c['ProducedItems']))
            for s in c['ProducedItems']:
                b.spawn(s, db)
        skins = d.get('Skins') or []
        b.u8(len(skins))
        for s in skins:
            b.str(s['Id']).str(t(s.get('Name'))).str(t(s.get('Description'))).str(stem(s['Texture'])).str(s.get('Condition'))
            sheets.add(s['Texture'])
            b.opt_i32(s.get('BuildDays')).opt_i32(s.get('BuildCost'))
            b.bool(s.get('BuildMaterials') is not None)
            if s.get('BuildMaterials') is not None:
                mats(b, db, s['BuildMaterials'])
            b.bool(s['ShowAsSeparateConstructionEntry']).str((s.get('Metadata') or {}).get('ChimneyPosition'))
        us = d['UpgradeSignTile']
        b.bool(d['FadeWhenBehind']).bool(d['DrawShadow']).f32(us['x']).f32(us['y']).f32(d['UpgradeSignHeight'])
        b.bool(d['AllowAnimalPregnancy']).bool(d['AllowsFlooringUnderneath']).strs(d.get('AddMailOnBuild'))
        mo = d['BuildMenuDrawOffset']
        meta = d.get('Metadata') or {}
        ch = meta.get('ChimneyPosition')   # and " <n> <x> <y>" for each ChimneyPosition<n>
        if ch:
            ch += ''.join(f' {n} {meta[k]}' for n in range(2, 5) if (k := f'ChimneyPosition{n}') in meta)
        b.i16(mo['x']).i16(mo['y']).str(d.get('BuildingType')).str(ch)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'buildings.bin').write_bytes(b.bytes())
    written = [out / 'buildings.bin']
    from pack_texture import stx_bytes, _stx8, PAGE
    from PIL import Image
    masks = []
    for tex in sorted(sheets):
        png = stg / 'art' / (tex.replace('\\', '/') + '.png')
        im = Image.open(png).convert('RGBA')
        assert im.width <= PAGE and im.height <= PAGE, png
        p = out / f'bld_{stem(tex)}.stx'
        mask = png.with_name(png.stem + '_PaintMask.png')
        if mask.exists() and 'Cabin' not in png.stem:   # a cabin is a farmhand's: never painted. BuildingPainter: every palette entry belongs to one region, so painting is a change of palette
            m = Image.open(mask).convert('RGBA')
            assert m.size == im.size, mask
            px = [(REGION.get(q, 0) if c[3] else 0, c if c[3] else (0, 0, 0, 0)) for c, q in zip(im.getdata(), m.getdata())]
            pal = sorted(set(px) | {(0, (0, 0, 0, 0))})
            assert len(pal) <= 256, f'{png}: {len(pal)} colours'
            at = {c: i for i, c in enumerate(pal)}
            p.write_bytes(_stx8(im.size, [c for _, c in pal], bytes(at[c] for c in px)))
            masks.append(f'bld_{stem(tex)}'.encode().ljust(24, b'\0') + bytes(r for r, _ in pal).ljust(256, b'\0'))
        else:
            p.write_bytes(stx_bytes(im))
        written.append(p)
    keys = []   # paint.bin: "PNT1", u8 keys, u8 sheets, keys x {char[24], u8 n, 3 x {char id[12], i8 darkest, i8 brightest}}, sheets x {char[24], u8 region[256]}
    for key, text in db.data('Data/PaintData').items():
        f = text.replace('\n', '').replace('\t', '').split('/')
        rs = [(f[i * 2].strip(), *map(int, f[i * 2 + 1].split())) for i in range(len(f) // 2) if f[i * 2].strip()]
        assert len(rs) <= 3 and all(len(r[0]) < 12 for r in rs), key
        keys.append(key.encode().ljust(24, b'\0') + bytes([len(rs)]) + b''.join(struct.pack('<12sbb', n.encode(), lo, hi) for n, lo, hi in rs).ljust(42, b'\0'))
    (out / 'paint.bin').write_bytes(b'PNT1' + bytes([len(keys), len(masks)]) + b''.join(keys) + b''.join(masks))
    written.append(out / 'paint.bin')
    pic = {n: stg / f'{n}.png' for n in ('textures/Cursors', 'art/LooseSprites/Cursors2')}
    # paintui.stx: BuildingPaintMenu's buttons (the 64 px ones at the size they are drawn)
    cur, cur2 = (Image.open(f).convert('RGBA') for f in pic.values())
    ui = Image.new('RGBA', (116, 16))
    for i, (sheet, box) in enumerate(((cur2, (80, 144, 96, 160)), (cur2, (96, 144, 112, 160)), (cur2, (96, 208, 112, 224)), (cur, (274, 284, 290, 300)),
                                      (cur, (0, 256, 64, 320)), (cur, (0, 192, 64, 256)), (cur, (128, 256, 192, 320)))):
        ui.paste(sheet.crop(box).resize((16, 16), Image.Resampling.NEAREST), (16 * i, 0))
    ui.paste(cur.crop((72, 256, 88, 276)).resize((4, 5), Image.Resampling.NEAREST), (112, 0))
    (out / 'paintui.stx').write_bytes(stx_bytes(ui))
    written.append(out / 'paintui.stx')
    c16 = stg / 'art/LooseSprites/Cursors_1_6.png'   # Building.draw: the gold clock turned off (498,368 13x9)
    p = out / 'bld_clockoff.stx'
    p.write_bytes(stx_bytes(Image.open(c16).convert('RGBA').crop((498, 368, 511, 377))))
    written.append(p)
    return written


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    w = pack(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')
    print(len(w), 'files')
