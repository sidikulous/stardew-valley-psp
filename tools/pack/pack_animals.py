#!/usr/bin/env python3
"""Data/FarmAnimals (StardewValley.GameData.FarmAnimals) -> animals.bin, read by src/game/animals/animal.c, plus each animal
sheet as anm_<texture stem>.stx (art("anm_White Chicken")), and the walking grids of the Farm and the animal houses
(the port keeps one map resident; animals walk in the others too).

animals.bin "SAN1" (ids.py Bin frame; text English with static tokens resolved):
  u16 n, then per animal in data order:
    str key, str DisplayName, str ShopDisplayName, str ShopDescription, str ShopMissingBuildingDescription, str House,
    str RequiredBuilding, i32 PurchasePrice, i32 SellPrice, str UnlockCondition
    u8 n + {str Condition, strs AnimalIds} AlternatePurchaseTypes
    i32 DaysToMature, i32 DaysToProduce, u8 n + {u16 object id, i32 MinimumFriendship, str Condition} ProduceItemIds,
    same DeluxeProduceItemIds, f32 DeluxeProduceCareDivisor, i32 DeluxeProduceMinimumFriendship,
    f32 DeluxeProduceLuckMultiplier, u8 ProduceOnMature, u8 HarvestType, str HarvestTool
    i32 FriendshipForFasterProduce, ProfessionForFasterProduce, ProfessionForHappinessBoost, ProfessionForQualityBoost,
    i32 HappinessDrain, i32 GrassEatAmount, u8 CanGetPregnant, u8 Gender, u8 n + u16 EggItemIds, i32 IncubationTime, u8 IncubatorParentSheetOffset,
    str BirthText, str Sound, str BabySound
    str texture stem, str harvested stem, str baby stem, u8 n + {str Id, f32 Weight, str tex, str harvested, str baby} Skins
    u8 SpriteWidth, SpriteHeight, u8 UseFlippedRightForLeft, u8 UseDoubleUniqueAnimationFrames, i32 SleepFrame,
    i16 EmoteOffset x y, i16 SwimOffset x y, u8 CanSwim, u8 BabiesFollowAdults, u8 CanEatGoldenCrackers
    f32 x y of UpDown, LeftRight, BabyUpDown, BabyLeftRight pet hitbox tile sizes
    4 x shadow (GetShadow for baby, baby swimming, adult, adult swimming): u8 has, u8 Visible, i16 Offset x y, f32 Scale (-1 null)
    str ShopTexture stem, i16 ShopSourceRect x y w h
    u8 n + {str StatName, str RequiredItemId, strs RequiredTags} StatToIncrementOnProduce
  u8 n maps, each: str name, u16 w h, u8 cell[w*h] (1 solid for a farm animal, 2 water, 4 Back "Trough", 8 open water
    for swimming, 16 Back "Passable": solid unless swimming, 32 no Back tile or "NoFurniture"), i16 ProduceArea x y w h (-1 none), u8 AutoFeed
usage: pack_animals.py [staging_dir] [assets_dir]
"""
import os, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db   # noqa: E402
from pack_map import FARMS   # noqa: E402

MAPS = [*FARMS, 'Coop', 'Coop2', 'Coop3', 'Barn', 'Barn2', 'Barn3']


def stem(tex):
    return None if tex is None else tex.replace('\\', '/').split('/')[-1]


def grid(stg, name):
    """GameLocation.isCollidingPosition's map part for a FarmAnimal: Back NPCBarrier (farms), TemporaryBarrier, Back
    Passable, Buildings tiles without Shadow / Passable / NPCPassable (animals don't pass action tiles)"""
    from pack_map import load_map, prop_str
    md = load_map(stg / 'maps' / f'{name}.map.json', [stg / 'maptex', stg / 'textures'])
    w, h = md['w'], md['h']
    L = {l['id']: l for l in md['layers']}

    def cell(lid, i):
        l = L.get(lid)
        if not l: return None, {}, {}
        c = l['cells'][i]
        if c is None and i in l['anims']:
            c = l['anims'][i][1][0]
        if c is None: return None, {}, {}
        return c, md['sheets'][c[0]]['idx'].get(c[1], {}), l['props'].get(i, {})
    out = bytearray(w * h)
    for i in range(w * h):
        bc, bidx, bcell = cell('Back', i)
        uc, uidx, ucell = cell('Buildings', i)
        f = 0
        if bc is not None:
            if 'NPCBarrier' in bcell and name in FARMS: f |= 1
            if 'TemporaryBarrier' in bcell: f |= 1
            if 'Passable' in bidx or 'Passable' in bcell: f |= 16   # skipped while swimming
            if 'Water' in bidx or 'Water' in bcell: f |= 2
            if 'Trough' in bidx or 'Trough' in bcell: f |= 4
        if bc is None or 'NoFurniture' in bidx or 'NoFurniture' in bcell: f |= 32   # isTilePlaceable
        if uc is not None and not ('Shadow' in uidx or 'Passable' in uidx or 'Passable' in ucell
                                   or 'NPCPassable' in uidx or 'NPCPassable' in ucell):
            f |= 1
        if f & 2 and uc is None: f |= 8   # isOpenWater: water with nothing on Buildings
        out[i] = f
    pa = prop_str(md['mapProps'].get('ProduceArea', '')).split()
    pa = [int(v) for v in pa[:4]] if len(pa) >= 4 else [-1, -1, -1, -1]
    return w, h, bytes(out), pa, prop_str(md['mapProps'].get('AutoFeed', '')) != ''


def pack(stg, out):
    stg, out = Path(stg), Path(out)
    db = Db(stg)
    data = db.data('Data/FarmAnimals')
    t = lambda s: db.text(s) if s else s   # noqa: E731
    b = Bin('SAN1')
    b.u16(len(data))
    sheets = set()

    def produce(lst):
        lst = lst or []
        b.u8(len(lst))
        for p in lst:
            b.u16(int(p['ItemId'])).i32(p['MinimumFriendship']).str(p['Condition'])

    def shadow(s):
        b.bool(s is not None).bool(s is None or s['Visible'])
        o = (s or {}).get('Offset') or {'x': 0, 'y': 0}
        b.i16(o['x']).i16(o['y']).f32(-1 if (s or {}).get('Scale') is None else s['Scale'])
    for key, d in data.items():
        b.str(key).str(t(d['DisplayName'])).str(t(d.get('ShopDisplayName'))).str(t(d.get('ShopDescription')))
        b.str(t(d.get('ShopMissingBuildingDescription'))).str(d['House']).str(d.get('RequiredBuilding'))
        b.i32(d['PurchasePrice']).i32(d['SellPrice']).str(d.get('UnlockCondition'))
        alt = d.get('AlternatePurchaseTypes') or []
        b.u8(len(alt))
        for a in alt:
            b.str(a.get('Condition')).strs(a['AnimalIds'])
        b.i32(d['DaysToMature']).i32(d['DaysToProduce'])
        produce(d.get('ProduceItemIds')); produce(d.get('DeluxeProduceItemIds'))
        b.f32(d['DeluxeProduceCareDivisor']).i32(d['DeluxeProduceMinimumFriendship']).f32(d['DeluxeProduceLuckMultiplier'])
        b.bool(d['ProduceOnMature']).u8(d['HarvestType']).str(d.get('HarvestTool'))
        b.i32(d['FriendshipForFasterProduce']).i32(d['ProfessionForFasterProduce']).i32(d['ProfessionForHappinessBoost'])
        b.i32(d['ProfessionForQualityBoost']).i32(d['HappinessDrain']).i32(d['GrassEatAmount'])
        b.bool(d['CanGetPregnant']).u8(d['Gender'])
        eggs = d.get('EggItemIds') or []
        b.u8(len(eggs))
        for e in eggs: b.u16(int(e))
        b.i32(d['IncubationTime']).u8(d.get('IncubatorParentSheetOffset', 1)).str(t(d.get('BirthText'))).str(d.get('Sound')).str(d.get('BabySound'))
        b.str(stem(d.get('Texture') or f'Animals\\{key}')).str(stem(d.get('HarvestedTexture'))).str(stem(d.get('BabyTexture')))
        for k in ('Texture', 'HarvestedTexture', 'BabyTexture'):
            if d.get(k): sheets.add(d[k])
        if not d.get('Texture'): sheets.add(f'Animals\\{key}')
        skins = d.get('Skins') or []
        b.u8(len(skins))
        for s in skins:
            b.str(s['Id']).f32(s['Weight']).str(stem(s.get('Texture'))).str(stem(s.get('HarvestedTexture'))).str(stem(s.get('BabyTexture')))
            for k in ('Texture', 'HarvestedTexture', 'BabyTexture'):
                if s.get(k): sheets.add(s[k])
        b.u8(d['SpriteWidth']).u8(d['SpriteHeight']).bool(d['UseFlippedRightForLeft']).bool(d['UseDoubleUniqueAnimationFrames'])
        b.i32(d['SleepFrame']).i16(d['EmoteOffset']['x']).i16(d['EmoteOffset']['y'])
        b.i16(d['SwimOffset']['x']).i16(d['SwimOffset']['y']).bool(d['CanSwim']).bool(d['BabiesFollowAdults'])
        b.bool(d['CanEatGoldenCrackers'])
        for k in ('UpDownPetHitboxTileSize', 'LeftRightPetHitboxTileSize', 'BabyUpDownPetHitboxTileSize', 'BabyLeftRightPetHitboxTileSize'):
            b.f32(d[k]['x']).f32(d[k]['y'])
        sh, sb = d.get('Shadow'), d.get('ShadowWhenBaby')   # FarmAnimalData.GetShadow
        shadow(sb or sh); shadow(d.get('ShadowWhenBabySwims') or sb or sh)
        sa = d.get('ShadowWhenAdult')
        shadow(sa or sh); shadow(d.get('ShadowWhenAdultSwims') or sa or sh)
        r = d['ShopSourceRect']
        b.str(stem(d.get('ShopTexture'))).i16(r['x']).i16(r['y']).i16(r['width']).i16(r['height'])
        st = d.get('StatToIncrementOnProduce') or []
        b.u8(len(st))
        for s in st:
            b.str(s['StatName']).str(s.get('RequiredItemId')).strs(s.get('RequiredTags'))
    b.u8(len(MAPS))
    for name in MAPS:
        w, h, cells, pa, auto = grid(stg, name)
        b.str(name).u16(w).u16(h)
        b.b += cells
        for v in pa: b.i16(v)
        b.bool(auto)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'animals.bin').write_bytes(b.bytes())
    written = [out / 'animals.bin']
    from pack_texture import stx_bytes, PAGE
    from PIL import Image
    for tex in sorted(sheets):
        png = stg / 'art' / (tex.replace('\\', '/') + '.png')
        im = Image.open(png).convert('RGBA')
        assert im.width <= PAGE and im.height <= PAGE, png
        p = out / f'anm_{stem(tex)}.stx'
        p.write_bytes(stx_bytes(im))
        written.append(p)
    return written


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    w = pack(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')
    print(len(w), 'files')
