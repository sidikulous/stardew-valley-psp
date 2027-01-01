#!/usr/bin/env python3
"""crops.json (+objects.json for prices/names) -> crops.bin

File (little-endian, packed, no padding):
    0 char[4] "SCR5" | 4 u16 count | 6 u16 record_size (=86) | 8 records, sorted by seedId
Record (86 bytes, struct '<HBBB8sHHBHIH24sBBHHBBBBBB6I'):
    0  u16 seedId       | 2  u8 seasons  bitmask 1<<SPRING,SUMMER,FALL,WINTER (clock.h order)
    3  u8  regrow (days, 0xFF = single harvest)  | 4 u8 nPhases
    5  u8  phaseDays[8] (unused tail = 0)        | 13 u16 harvestId
    15 u16 sellPrice    | 17 u8 xp  | 18 u16 spriteRow (Stardew SpriteIndex row in crops.png)
    20 u32 tint         0xAARRGGBB of TintColors[0] (alpha 0xFF), 0 = no TintColors (non-flower)
    24 u16 seedPrice    shop price = 2 * objects[seedId].Price (Pierre's markup); 0 = not sold
    26 char[24] name    objects[harvestId].Name, ASCII, NUL-padded (<= 23 chars + NUL)
    50 u8 harvestMin    HarvestMinStack (default 1) | 51 u8 harvestMax  HarvestMaxStack (default 1)
    52 u16 maxIncPerLvl HarvestMaxIncreasePerFarmingLevel x10000 (rounded)
    54 u16 extraChance  ExtraHarvestChance x10000 (rounded)
    56 u8 harvestMethod 0 = Grab (hand), 1 = Scythe | 57 u8 raised  IsRaised (trellis: blocks walking)
    58 u8 flags bit 0 IsPaddyCrop, bit 1 !NeedsWatering | 59 u8 minQuality 60 u8 maxQuality (Stardew 0/1/2/4; 0xFF = no max)
    61 u8 nTints | 62 u32 tints[6] every TintColors entry, 0xAARRGGBB
u16 fields at odd offsets 13/15 -> read with a packed struct or byte-assembly on MIPS.

Input: Data/Crops and Data/Objects as they are (tools/unpack). A field that isn't there stops the packer. xp = Crop.harvest's
round(16*ln(0.018*price+1)). TintColors: "#RRGGBB[AA]", "R G B[ A]" / "R,G,B", or an XNA colour name (PIL's CSS/X11 table has them).
IDs: "(O)" prefix stripped; numeric -> int; non-numeric (1.6 "CarrotSeeds") -> 0x8000+k in sorted
order, map written to crops.ids.json.

usage: pack_crops.py crops.json objects.json out_dir
"""
import json, math, struct, sys
from PIL import ImageColor
from pathlib import Path

REC = struct.Struct('<HBBB8sHHBHIH24sBBHHBBBBBB6I')


def norm_id(v):
    return str(v).removeprefix('(O)')


def tint_argb(colors):
    """First TintColors entry -> 0xAARRGGBB (0 if none). Mirrors Stardew Utility.StringToColor formats."""
    if not colors:
        return 0
    s = str(colors[0]).strip()
    nums = s.replace(',', ' ').split()
    if all(n.isdigit() for n in nums) and len(nums) in (3, 4):
        r, g, b, a = (list(map(int, nums)) + [255])[:4]
    else:   # "#RRGGBB[AA]" or a color name; raises ValueError on unknown names (fail loud)
        r, g, b, a = (*ImageColor.getrgb(s), 255)[:4]
    return a << 24 | r << 16 | g << 8 | b


def pack_crops(crops_json, objects_json, out_dir):
    crops, objs = (json.loads(Path(p).read_text(encoding='utf-8')) for p in (crops_json, objects_json))
    rows = []
    for sid, c in crops.items():
        days, tints, hid = c['DaysInPhase'], c['TintColors'] or [], norm_id(c['HarvestItemId'])
        if not 1 <= len(days) <= 6 or len(tints) > 6:       # crop.h CROP_MAX_PHASES, tints[6]
            raise ValueError(f'{sid}: {len(days)} phases, {len(tints)} tint colours')
        price = objs[hid]['Price']
        rows.append(dict(seed=sid, harvest=hid, seasons=sum(1 << s for s in c['Seasons']),
                         regrow=c['RegrowDays'] if c['RegrowDays'] > 0 else 0xFF, days=days, price=price,
                         # Crop.harvest turns a sunflower into its seeds before it reads the price
                         xp=int(16 * math.log(0.018 * (objs['431']['Price'] if hid == '421' else price) + 1) + 0.5),
                         sprite=c['SpriteIndex'], tint=tint_argb(tints), seed_price=2 * objs[sid]['Price'],
                         name=objs[hid]['Name'].encode('ascii')[:23],   # 's' NUL-pads; keep >= 1 NUL
                         hmin=c['HarvestMinStack'], hmax=c['HarvestMaxStack'],
                         inc=round(10000 * c['HarvestMaxIncreasePerFarmingLevel']), extra=round(10000 * c['ExtraHarvestChance']),
                         scythe=int(c['HarvestMethod'] == 1), raised=int(c['IsRaised']),
                         flags=int(c['IsPaddyCrop']) | int(not c['NeedsWatering']) << 1,
                         qmin=c['HarvestMinQuality'], qmax=0xFF if c['HarvestMaxQuality'] is None else c['HarvestMaxQuality'],
                         tints=[tint_argb([t]) for t in tints]))

    strs = sorted({i for r in rows for i in (r['seed'], r['harvest']) if not i.isdigit()})
    idmap = {s: 0x8000 + k for k, s in enumerate(strs)}
    num = lambda i: idmap[i] if i in idmap else int(i)
    recs = []
    for r in rows:
        try:
            recs.append(REC.pack(num(r['seed']), r['seasons'], r['regrow'], len(r['days']), bytes(r['days']),
                                 num(r['harvest']), r['price'], r['xp'], r['sprite'], r['tint'],
                                 r['seed_price'], r['name'], r['hmin'], r['hmax'], r['inc'], r['extra'],
                                 r['scythe'], r['raised'], r['flags'], r['qmin'], r['qmax'], len(r['tints']),
                                 *(r['tints'] + [0] * 6)[:6]))
        except (struct.error, ValueError) as e:
            raise ValueError(f'crop {r["seed"]}: {e}') from None
    recs.sort(key=lambda b: int.from_bytes(b[:2], 'little'))  # by seedId
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / 'crops.bin').write_bytes(b'SCR5' + struct.pack('<HH', len(recs), REC.size) + b''.join(recs))
    written = [out / 'crops.bin']
    if idmap:
        (out / 'crops.ids.json').write_text(json.dumps(idmap, indent=1))
        written.append(out / 'crops.ids.json')
    return written


if __name__ == '__main__':
    assert tint_argb(['Red']) == 0xFFFF0000 and tint_argb(['#237FFF', 'x']) == 0xFF237FFF
    assert tint_argb(['10 20 30']) == 0xFF0A141E and tint_argb([]) == 0
    a = sys.argv[1:]
    if len(a) != 3:
        sys.exit(__doc__)
    for p in pack_crops(*a):
        print(p)
