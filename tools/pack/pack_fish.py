#!/usr/bin/env python3
"""Data/Fish + the fishing parts of Data/Locations (Fish, FishAreas) -> assets/fish.bin, read by src/game/fishing/fishdata.c.

fish.bin "SFH1" (ids.py Bin frame: str = u32 pool offset, 0xFFFFFFFF null; lists u16 count):
  u16 nfish, Data/Fish in data order (CrabPot.DayUpdate walks it in that order):
    str key; u16 object id (Item.id); u8 flags (1 trap entry, 2 field 1 is an int, 4 isTutorialFish,
    8 its row says "spring summer fall winter": the TV's fishing report skips it);
    i16 difficulty (0 when not an int); u8 motion (0 mixed 1 dart 2 smooth 3 sinker 4 floater, 255 other);
    i16 min size, max size (fields 3/4; trap entries: fields 5/6, default 1/10 as CrabPot.checkForAction);
    u8 ntimes + i16 pairs (field 5 "600 2600 ..."); u8 weather (0 both 1 sunny 2 rainy);
    i16 max depth (9); f32 chance (10); f32 depth multiplier (11); i16 min fishing level (12);
    trap: f32 chance (field 2) + strs water types (field 4, split on spaces)
  u16 nlocs, Data/Locations entries that have fish or fish areas, sorted by key (bytes):
    str name; u16 nfish x SpawnFishData (data order):
      spawn (ids.Bin.spawn, Condition included); f32 Chance; i8 Season (-1 null, 0 spring..3 winter); str FishAreaId;
      u8 has BobberPosition + i32 x,y,w,h; u8 has PlayerPosition + i32 x,y,w,h; i32 MinFishingLevel,
      MinDistanceFromShore, MaxDistanceFromShore; u8 ApplyDailyLuck; f32 CuriosityLureBuff, SpecificBaitBuff,
      SpecificBaitMultiplier; i32 CatchLimit; u8 CanUseTrainingRod (bool?: 0 false 1 true 2 null); u8 IsBossFish;
      str SetFlagOnCatch; u8 RequireMagicBait; i32 Precedence; u8 IgnoreFishDataRequirements; u8 CanBeInherited;
      qmods ChanceModifiers + u8 mode; f32 ChanceBoostPerLuckLevel; u8 UseFishCaughtSeededRandom
    u16 nareas x FishAreaData (data order: TryGetFishAreaForTile's first unbounded area wins):
      str id; u8 has Position + i32 x,y,w,h; strs CrabPotFishTypes; f32 CrabPotJunkChance
usage: pack_fish.py [staging_dir] [assets_dir]"""
import os, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db   # noqa: E402

MOTION = {'mixed': 0, 'dart': 1, 'smooth': 2, 'sinker': 3, 'floater': 4}
WEATHER = {'both': 0, 'sunny': 1, 'rainy': 2}


def as_int(s):
    try:
        return int(s)
    except (TypeError, ValueError):
        return None


def rect(b, r):
    b.u8(1 if r else 0)
    for k in ('x', 'y', 'width', 'height'):
        b.i32(r[k] if r else 0)


def pack(stg, out):
    db = Db(stg)
    fish, locs = db.data('Data/Fish'), db.data('Data/Locations')
    b = Bin('SFH1')
    b.u16(len(fish))
    for key, raw in fish.items():
        f = raw.split('/')
        r = db.resolve('(O)' + key)
        assert r and r[0] == 2, key
        trap = len(f) > 1 and f[1] == 'trap'
        diff = as_int(f[1]) if len(f) > 1 else None
        tut = len(f) > 13 and f[13].lower() == 'true'
        b.str(key).u16(r[1]).u8((1 if trap else 0) | (2 if diff is not None else 0) | (4 if tut else 0) | (8 if 'spring summer fall winter' in raw else 0))
        b.i16(diff or 0).u8(255 if trap else MOTION.get(f[2].lower(), 255))
        if trap:
            b.i16(as_int(f[5]) if len(f) > 5 else 1).i16(as_int(f[6]) if len(f) > 5 else 10)
            b.u8(0).u8(0).i16(0).f32(0).f32(0).i16(0)
            b.f32(float(f[2])).strs(f[4].split())
            continue
        b.i16(int(f[3])).i16(int(f[4]))
        t = [int(x) for x in f[5].split()]
        assert len(t) % 2 == 0 and len(t) <= 16, (key, t)
        b.u8(len(t) // 2)
        for x in t:
            b.i16(x)
        b.u8(WEATHER[f[7]]).i16(int(f[9])).f32(float(f[10])).f32(float(f[11])).i16(int(f[12]))
        b.f32(0).strs([])
    rows = [(k, v) for k, v in locs.items() if v.get('Fish') or v.get('FishAreas')]
    rows.sort(key=lambda kv: kv[0].encode())
    b.u16(len(rows))
    for name, v in rows:
        sp = v.get('Fish') or []
        b.str(name).u16(len(sp))
        for s in sp:
            b.spawn(s, db)
            season = s.get('Season')
            b.f32(s['Chance']).i8(-1 if season is None else season).str(s.get('FishAreaId'))
            rect(b, s.get('BobberPosition'))
            rect(b, s.get('PlayerPosition'))
            b.i32(s['MinFishingLevel']).i32(s['MinDistanceFromShore']).i32(s['MaxDistanceFromShore'])
            b.bool(s['ApplyDailyLuck']).f32(s['CuriosityLureBuff']).f32(s['SpecificBaitBuff']).f32(s['SpecificBaitMultiplier'])
            b.i32(s['CatchLimit']).opt_bool(s.get('CanUseTrainingRod')).bool(s['IsBossFish']).str(s.get('SetFlagOnCatch'))
            b.bool(s['RequireMagicBait']).i32(s['Precedence']).bool(s['IgnoreFishDataRequirements']).bool(s['CanBeInherited'])
            b.qmods(s.get('ChanceModifiers')).u8(s['ChanceModifierMode']).f32(s['ChanceBoostPerLuckLevel'])
            b.bool(s['UseFishCaughtSeededRandom'])
        areas = v.get('FishAreas') or {}
        b.u16(len(areas))
        for aid, a in areas.items():
            b.str(aid)
            rect(b, a.get('Position'))
            b.strs(a.get('CrabPotFishTypes') or []).f32(a['CrabPotJunkChance'])
    p = Path(out) / 'fish.bin'
    p.write_bytes(b.bytes())
    return [p]


if __name__ == '__main__':
    root, a = Path(__file__).resolve().parents[2], sys.argv[1:]
    for f in pack(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets'):
        print(f, f.stat().st_size, 'bytes')
