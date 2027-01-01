#!/usr/bin/env python3
"""The family's data and art (src/game/people/marriage_data.c, pet.c, horse.c, child.c).

family.bin "SFM1" (ids.py Bin frame):
  u16 n spouse rows (every Data/Characters entry, data order):
    str name, u8 IsDarkSkinned, str SpouseAdopts, str SpouseWantsChildren,
    str SpouseRoom.MapAsset ("spouseRooms" when null), i16 MapSourceRect x y w h (default 0 0 6 9),
    i16 spot x y: the Paths tile 7 inside that rect of Maps/<MapAsset> (FarmHouse.loadSpouseRoom), -1 -1 if none or the
      map isn't staged (staging/maps/ov/<asset>.map.json),
    u8 has SpousePatio, str MapAsset ("spousePatios"), i16 MapSourceRect x y w h (default 0 0 4 4),
    i16 SpriteAnimationPixelOffset x y, u8 n + {i16 frame, i16 ms (100 when missing)} SpriteAnimationFrames,
    strs SpouseFloors, strs SpouseWallpapers, i16 KissSpriteIndex, u8 KissSpriteFacingRight
  u16 n Data/Weddings EventScript: str key, str script
  u16 n Attendees: str key, str Id, str Condition, str Setup, str Celebration, u8 IgnoreUnlockConditions

pets.bin "SPT1": Data/Pets, see pack_pets below.
Sheets: Animals/<pet textures>, Animals/horse, Characters/Baby*, Characters/Toddler* -> fam_<stem>.stx (art("fam_cat"));
Characters/Farmer/hats_animals -> fam_hats_<row>.stx, twelve hats a row (240x80).
usage: pack_family.py [staging_dir] [assets_dir]
"""
import json, os, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db   # noqa: E402

KIDS = ['Baby', 'Baby_dark', 'Toddler', 'Toddler_dark', 'Toddler_girl', 'Toddler_girl_dark']


def rect(r, default):
    if not r:
        return default
    return [r['x'], r['y'], r['width'], r['height']]


def stem(tex):
    return None if tex is None else tex.replace('\\', '/').split('/')[-1]


def room_spot(stg, asset, r):
    """the first tile (x then y, as Rectangle.GetPoints) of rect r whose Paths index is 7, relative to the rect"""
    f = stg / 'maps' / 'ov' / f'{asset}.map.json'
    m = json.loads(f.read_text(encoding='utf-8'))
    cells, w = m['layers'].get('Paths'), m['w']   # global ids, -1 = no tile
    if not cells:
        return -1, -1
    first = sorted(s['firstGid'] for s in m['tilesheets'])
    for x in range(r[0], r[0] + r[2]):
        for y in range(r[1], r[1] + r[3]):
            gid = cells[y * w + x]
            if gid >= 0 and gid - max(f for f in first if f <= gid) == 7:
                return x - r[0], y - r[1]
    return -1, -1


def pack_pets(db):
    """pets.bin "SPT1":
      u16 n pet types (data order): str key, str DisplayName (resolved), str BarkSound, str ContentSound,
        i32 RepeatContentSoundAfter, i16 EmoteOffset x y, i16 EventOffset x y, str AdoptionEventLocation, str AdoptionEventId,
        i32 MoveSpeed, f32 SleepOnBedChance, SleepNearBedChance, SleepOnRugChance, f32 GiftChance,
        u16 n behaviors: str Id, u8 IsSideBehavior, u8 RandomizeDirection, i8 Direction (-1 null), u8 WalkInDirection,
          i32 MoveSpeed, str SoundOnStart, i32 SoundRangeFromBorder, i32 SoundRange, u8 SoundIsVoice, i32 Shake,
          u8 n + {i16 Frame, i32 Duration, u8 HitGround, u8 Jump, str Sound, i32 SoundRangeFromBorder, i32 SoundRange,
                  u8 SoundIsVoice} Animation, u8 LoopMode, i32 AnimationMinimumLoops, AnimationMaximumLoops,
          changes AnimationEndBehaviorChanges, i32 Duration, MinimumDuration, MaximumDuration, changes TimeoutBehaviorChanges,
          changes PlayerNearbyBehaviorChanges, f32 RandomBehaviorChangeChance, changes RandomBehaviorChanges,
          changes JumpLandBehaviorChanges
          (changes = u16 n (0xFFFF null) + {f32 Weight, u8 OutsideOnly, str Up, str Down, str Left, str Right, str Behavior})
        u16 n gifts: spawn (ids.py Bin.spawn, with Condition), i32 MinimumFriendshipThreshold, f32 Weight
        u16 n breeds: str Id, str Texture stem, str IconTexture stem, i16 IconSourceRect x y w h, u8 CanBeChosenAtStart,
          u8 CanBeAdoptedFromMarnie, i32 AdoptionPrice, str BarkOverride, f32 VoicePitch
    """
    pets = db.data('Data/Pets')
    b = Bin('SPT1')
    b.u16(len(pets))
    sheets = set()

    def changes(lst):
        if lst is None:
            b.u16(0xFFFF)
            return
        b.u16(len(lst))
        for c in lst:
            b.f32(c.get('Weight', 1)).bool(c.get('OutsideOnly')).str(c.get('UpBehavior')).str(c.get('DownBehavior'))
            b.str(c.get('LeftBehavior')).str(c.get('RightBehavior')).str(c.get('Behavior'))
    for key, p in pets.items():
        b.str(key).str(db.text(p.get('DisplayName')) if p.get('DisplayName') else key)
        b.str(p.get('BarkSound')).str(p.get('ContentSound')).i32(p.get('RepeatContentSoundAfter', -1))
        eo, vo = p.get('EmoteOffset') or {'x': 0, 'y': 0}, p.get('EventOffset') or {'x': 0, 'y': 0}
        b.i16(eo['x']).i16(eo['y']).i16(vo['x']).i16(vo['y'])
        b.str(p.get('AdoptionEventLocation')).str(p.get('AdoptionEventId')).i32(p.get('MoveSpeed', 2))
        b.f32(p.get('SleepOnBedChance', 0.05)).f32(p.get('SleepNearBedChance', 0.3)).f32(p.get('SleepOnRugChance', 0.5))
        b.f32(p.get('GiftChance', 0.2))
        beh = p.get('Behaviors') or []
        b.u16(len(beh))
        for x in beh:
            d = x.get('Direction')
            dirs = {'Up': 0, 'Right': 1, 'Down': 2, 'Left': 3}   # Utility.TryParseDirection ignores case
            b.str(x['Id']).bool(x.get('IsSideBehavior')).bool(x.get('RandomizeDirection')).i8(dirs.get(d.capitalize(), -1) if d is not None else -1)
            b.bool(x.get('WalkInDirection')).i32(x.get('MoveSpeed', -1)).str(x.get('SoundOnStart'))
            b.i32(x.get('SoundRangeFromBorder', -1)).i32(x.get('SoundRange', -1)).bool(x.get('SoundIsVoice')).i32(x.get('Shake', 0))
            an = x.get('Animation') or []
            b.u8(len(an))
            for f in an:
                b.i16(f['Frame']).i32(f['Duration']).bool(f.get('HitGround')).bool(f.get('Jump')).str(f.get('Sound'))
                b.i32(f.get('SoundRangeFromBorder', -1)).i32(f.get('SoundRange', -1)).bool(f.get('SoundIsVoice'))
            b.u8(x.get('LoopMode', 0)).i32(x.get('AnimationMinimumLoops', -1)).i32(x.get('AnimationMaximumLoops', -1))
            changes(x.get('AnimationEndBehaviorChanges'))
            b.i32(x.get('Duration', -1)).i32(x.get('MinimumDuration', -1)).i32(x.get('MaximumDuration', -1))
            changes(x.get('TimeoutBehaviorChanges'))
            changes(x.get('PlayerNearbyBehaviorChanges'))
            b.f32(x.get('RandomBehaviorChangeChance', 0))
            changes(x.get('RandomBehaviorChanges'))
            changes(x.get('JumpLandBehaviorChanges'))
        gifts = p.get('Gifts') or []
        b.u16(len(gifts))
        for g in gifts:
            b.spawn(g, db).i32(g.get('MinimumFriendshipThreshold', 1000)).f32(g.get('Weight', 1))
        br = p.get('Breeds') or []
        b.u16(len(br))
        for x in br:
            sheets.add(x['Texture'])
            ir = x.get('IconSourceRect') or {'x': 0, 'y': 0, 'width': 16, 'height': 16}
            b.str(x['Id']).str(stem(x['Texture'])).str(stem(x.get('IconTexture')))
            b.i16(ir['x']).i16(ir['y']).i16(ir['width']).i16(ir['height'])
            b.bool(x.get('CanBeChosenAtStart')).bool(x.get('CanBeAdoptedFromMarnie')).i32(x.get('AdoptionPrice', 40000))
            b.str(x.get('BarkOverride')).f32(x.get('VoicePitch', 1))
    return b, sheets


def pack(staging, assets):
    stg, out = Path(staging), Path(assets)
    db = Db(stg)
    chars = db.data('Data/Characters')
    b = Bin('SFM1')
    b.u16(len(chars))
    for name, c in chars.items():
        room = c.get('SpouseRoom') or {}
        asset = room.get('MapAsset') or 'spouseRooms'
        r = rect(room.get('MapSourceRect'), [0, 0, 6, 9])
        sx, sy = room_spot(stg, asset, r)
        b.str(name).bool(c.get('IsDarkSkinned')).str(c.get('SpouseAdopts')).str(c.get('SpouseWantsChildren'))
        b.str(asset)
        for v in r: b.i16(v)
        b.i16(sx).i16(sy)
        pat = c.get('SpousePatio')
        b.bool(pat is not None).str((pat or {}).get('MapAsset') or 'spousePatios')
        for v in rect((pat or {}).get('MapSourceRect'), [0, 0, 4, 4]): b.i16(v)
        off = (pat or {}).get('SpriteAnimationPixelOffset') or {'x': 0, 'y': 0}
        b.i16(off['x']).i16(off['y'])
        fr = [f for f in ((pat or {}).get('SpriteAnimationFrames') or []) if f]
        b.u8(len(fr))
        for f in fr:
            b.i16(f[0]).i16(f[1] if len(f) > 1 else 100)
        b.strs(c.get('SpouseFloors') or []).strs(c.get('SpouseWallpapers') or [])
        b.i16(c.get('KissSpriteIndex', 28)).bool(c.get('KissSpriteFacingRight', True))
    wed = db.data('Data/Weddings')
    es = wed.get('EventScript') or {}
    b.u16(len(es))
    for k, v in es.items():
        b.str(k).str(v)
    at = wed.get('Attendees') or {}
    b.u16(len(at))
    for k, a in at.items():
        b.str(k).str(a['Id']).str(a.get('Condition')).str(a.get('Setup')).str(a.get('Celebration')).bool(a.get('IgnoreUnlockConditions'))
    out.mkdir(parents=True, exist_ok=True)
    (out / 'family.bin').write_bytes(b.bytes())
    written = [out / 'family.bin']
    pb, sheets = pack_pets(db)
    (out / 'pets.bin').write_bytes(pb.bytes())
    written.append(out / 'pets.bin')
    from pack_texture import stx_bytes, PAGE
    from PIL import Image
    for tex in sorted(sheets) + ['Animals/horse'] + [f'Characters/{k}' for k in KIDS]:
        png = stg / 'art' / (tex.replace('\\', '/') + '.png')
        im = Image.open(png).convert('RGBA')
        assert im.width <= PAGE and im.height <= PAGE, png
        p = out / f'fam_{stem(tex)}.stx'
        p.write_bytes(stx_bytes(im))
        written.append(p)
    hats = Image.open(stg / 'art/Characters/Farmer/hats_animals.png').convert('RGBA')   # Hat.draw(useAnimalTexture)
    for r in range(hats.height // 80):
        p = out / f'fam_hats_{r}.stx'
        p.write_bytes(stx_bytes(hats.crop((0, r * 80, 240, r * 80 + 80))))
        written.append(p)
    return written


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    w = pack(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')
    print(len(w), 'files')
