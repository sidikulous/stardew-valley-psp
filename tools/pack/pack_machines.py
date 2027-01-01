#!/usr/bin/env python3
"""Data/Machines (StardewValley.GameData.Machines) packed whole -> machines.bin, read by src/game/items/data_machines.c.
Every field is kept so Object.cs / MachineDataUtility.cs behaviour can be ported on top of it.

machines.bin "SMC1" (ids.py Bin frame; lists u16 count, 0xFFFF = null; text fields = English, static tokens
resolved; item_ref = str id + u8 kind + u16 id, kind 0 for tokens like DROP_IN / item queries):
  u16 nmachines, then per machine (data order):
    item_ref key ("(BC)12")         u8 HasInput, u8 HasOutput, str InteractMethod
    u16 nOutputRules + per rule:
      str Id
      u16 nTriggers + {str Id, u8 Trigger (MachineOutputTrigger flags: 1 ItemPlacedInMachine, 2 OutputCollected,
                       4 MachinePutDown, 8 DayUpdate), item_ref RequiredItemId, strs RequiredTags,
                       i32 RequiredCount, str Condition}
      u8 UseFirstValidOutput
      u16 nOutputItem + {spawn (ids.Bin.spawn, Condition included), u8 method (OUTPUT_METHODS index + 1, 0 none),
                         str OutputMethod raw, u8 CopyColor, u8 CopyPrice, u8 CopyQuality,
                         i8 PreserveType (Object.PreserveType index, -1 null), str PreserveType raw, str PreserveId,
                         i32 IncrementMachineParentSheetIndex, qmods PriceModifiers + u8 mode, strmap CustomData}
      i32 MinutesUntilReady, i32 DaysUntilReady, str InvalidCountMessage, u8 RecalculateOnCollect
    u16 nAdditionalConsumedItems + {item_ref ItemId, i32 RequiredCount, str InvalidCountMessage}
    u16 nPreventTimePass + u8 each (MachineTimeBlockers: 0 Outside, 1 Inside, 2 Spring, 3 Summer, 4 Fall,
                                    5 Winter, 6 Sun, 7 Rain, 8 Always)
    qmods ReadyTimeModifiers + u8 mode
    str InvalidItemMessage, str InvalidItemMessageCondition, str InvalidCountMessage
    effects LoadEffects, effects WorkingEffects: u16 n + {str Id, str Condition, u16 nSounds + {str Id, i32 Delay},
            i32 Interval, u16 nFrames + i32 each, i32 ShakeDuration, u16 nTemporarySprites + sprite}
      sprite (TemporaryAnimatedSpriteDefinition): str Id, str Condition, str Texture, i16 x, y, w, h (SourceRect),
            f32 Interval, i32 Frames, i32 Loops, f32 offset x, y, u8 Flicker, u8 Flip, f32 SortOffset, AlphaFade,
            Scale, ScaleChange, Rotation, RotationChange, str Color
    f32 WorkingEffectChance, u8 AllowLoadWhenFull, u8 WobbleWhileWorking,
    u8 has_light + f32 Radius + str Color (LightWhileWorking),
    u8 ShowNextIndexWhileWorking, u8 ShowNextIndexWhenReady, u8 AllowFairyDust, u8 IsIncubator,
    u8 OnlyCompleteOvernight, str ClearContentsOvernightCondition,
    stats StatsToIncrementWhenLoaded, stats StatsToIncrementWhenHarvested:
      u16 n + {str Id, item_ref RequiredItemId, strs RequiredTags, str StatName}
    str ExperienceGainOnHarvest, strmap CustomFields

usage: pack_machines.py staging_dir out_dir
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db   # noqa: E402

# OutputMethod delegates in 1.6.15 data ("<Type>, Stardew Valley: <Method>"); index + 1 is the packed id
OUTPUT_METHODS = ['StardewValley.Objects.Cask, Stardew Valley: OutputCask',
                  'StardewValley.Object, Stardew Valley: OutputIncubator',
                  'StardewValley.Object, Stardew Valley: OutputDeconstructor',
                  'StardewValley.Object, Stardew Valley: OutputSeedMaker',
                  'StardewValley.Object, Stardew Valley: OutputGeodeCrusher',
                  'StardewValley.Object, Stardew Valley: OutputSolarPanel',
                  'StardewValley.Object, Stardew Valley: OutputStatueOfEndlessFortune',
                  'StardewValley.Object, Stardew Valley: OutputMushroomLog',
                  'StardewValley.Object, Stardew Valley: OutputAnvil']
PRESERVE = ['Wine', 'Jelly', 'Pickle', 'Juice', 'Roe', 'AgedRoe', 'Honey', 'Bait', 'DriedFruit', 'DriedMushroom',
            'SmokedFish']


def lst(b, v):
    b.u16(0xFFFF if v is None else len(v))
    return v or []


def effects(b, db, v):
    for e in lst(b, v):
        b.str(e['Id']).str(e.get('Condition'))
        for s in lst(b, e.get('Sounds')):
            b.str(s['Id']).i32(s['Delay'])
        b.i32(e['Interval'])
        for f in lst(b, e.get('Frames')):
            b.i32(f)
        b.i32(e['ShakeDuration'])
        for t in lst(b, e.get('TemporarySprites')):
            r, o = t['SourceRect'], t['PositionOffset']
            b.str(t['Id']).str(t.get('Condition')).str(t.get('Texture'))
            b.i16(r['x']).i16(r['y']).i16(r['width']).i16(r['height'])
            b.f32(t['Interval']).i32(t['Frames']).i32(t['Loops']).f32(o['x']).f32(o['y'])
            b.bool(t['Flicker']).bool(t['Flip'])
            for k in ('SortOffset', 'AlphaFade', 'Scale', 'ScaleChange', 'Rotation', 'RotationChange'):
                b.f32(t[k])
            b.str(t.get('Color'))


def stats(b, db, v):
    for s in lst(b, v):
        b.str(s['Id']).item_ref(s.get('RequiredItemId'), db).strs(s.get('RequiredTags')).str(s['StatName'])


def pack_machines(db, out_dir):
    ms = db.data('Data/Machines')
    b = Bin('SMC1')
    b.u16(len(ms))
    nrules = 0
    for key, m in ms.items():
        assert db.resolve(key), key
        b.item_ref(key, db).bool(m['HasInput']).bool(m['HasOutput']).str(m.get('InteractMethod'))
        for r in lst(b, m.get('OutputRules')):
            nrules += 1
            b.str(r['Id'])
            for t in lst(b, r.get('Triggers')):
                b.str(t['Id']).u8(t['Trigger']).item_ref(t.get('RequiredItemId'), db)
                b.strs(t.get('RequiredTags')).i32(t['RequiredCount']).str(t.get('Condition'))
            b.bool(r['UseFirstValidOutput'])
            for o in lst(b, r.get('OutputItem')):
                b.spawn(o, db)
                om = o.get('OutputMethod')
                assert om is None or om in OUTPUT_METHODS, ('unknown OutputMethod', key, om)
                pt = o.get('PreserveType')
                assert pt is None or pt in PRESERVE, ('unknown PreserveType', key, pt)
                b.u8(0 if om is None else OUTPUT_METHODS.index(om) + 1).str(om)
                b.bool(o['CopyColor']).bool(o['CopyPrice']).bool(o['CopyQuality'])
                b.i8(-1 if pt is None else PRESERVE.index(pt)).str(pt).str(o.get('PreserveId'))
                b.i32(o['IncrementMachineParentSheetIndex'])
                b.qmods(o.get('PriceModifiers')).u8(o['PriceModifierMode']).strmap(o.get('CustomData'))
            b.i32(r['MinutesUntilReady']).i32(r['DaysUntilReady']).str(db.text(r.get('InvalidCountMessage')))
            b.bool(r['RecalculateOnCollect'])
        for a in lst(b, m.get('AdditionalConsumedItems')):
            b.item_ref(a['ItemId'], db).i32(a['RequiredCount']).str(db.text(a.get('InvalidCountMessage')))
        for p in lst(b, m.get('PreventTimePass')):
            b.u8(p)
        b.qmods(m.get('ReadyTimeModifiers')).u8(m['ReadyTimeModifierMode'])
        b.str(db.text(m.get('InvalidItemMessage'))).str(m.get('InvalidItemMessageCondition'))
        b.str(db.text(m.get('InvalidCountMessage')))
        effects(b, db, m.get('LoadEffects'))
        effects(b, db, m.get('WorkingEffects'))
        b.f32(m['WorkingEffectChance']).bool(m['AllowLoadWhenFull']).bool(m['WobbleWhileWorking'])
        lw = m.get('LightWhileWorking')
        b.bool(lw is not None).f32(lw['Radius'] if lw else 0).str(lw.get('Color') if lw else None)
        for k in ('ShowNextIndexWhileWorking', 'ShowNextIndexWhenReady', 'AllowFairyDust', 'IsIncubator',
                  'OnlyCompleteOvernight'):
            b.bool(m[k])
        b.str(m.get('ClearContentsOvernightCondition'))
        stats(b, db, m.get('StatsToIncrementWhenLoaded'))
        stats(b, db, m.get('StatsToIncrementWhenHarvested'))
        b.str(m.get('ExperienceGainOnHarvest')).strmap(m.get('CustomFields'))
    data = b.bytes()
    with open(os.path.join(out_dir, 'machines.bin'), 'wb') as f:
        f.write(data)
    print(f'pack_machines: {len(ms)} machines, {nrules} output rules, machines.bin {len(data)} B')
    return [Path(out_dir) / 'machines.bin']


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    pack_machines(Db(sys.argv[1]), sys.argv[2])
