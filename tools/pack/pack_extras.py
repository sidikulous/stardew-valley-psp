#!/usr/bin/env python3
"""The living-world extras -> assets/: Data/SpecialOrders as orders.bin (read by src/game/progress/special_order.c), and the
sheets the extras draw whole (SHEETS).

orders.bin "SSO1" (ids.py Bin frame), orders in data order (UpdateAvailableSpecialOrders walks them that way):
  u16 n, then per order:
    str key, str Name, str Requester, u8 Duration (QuestDuration), u8 Repeatable, str RequiredTags, str Condition,
    str OrderType, str SpecialRule, str Text, str ItemToRemoveOnEnd, str MailToRemoveOnEnd
    u8 n RandomizedElements: str Name, u8 n Values: str RequiredTags, str Value,
        u8 n picks (PICK_ITEM: each name resolved the way GetSpecialOrder does, ItemRegistry.GetData or else
        Utility.fuzzyItemSearch on internal names): str qualified id
    u8 n Objectives: str Type, str Text, str RequiredCount, strmap Data
    u8 n Rewards: str Type, strmap Data
critters.bin "SCR1": the wild trees woodpeckers may land on (Data/WildTrees AllowWoodpeckers; critter.c):
  u8 n, then per tree: u8 type, u8 AllowWoodpeckers
desertfest.bin "SDF1": u8 n stall keepers: str name, u8 days (bit d-1: a schedule of their own); u16 n outfits: u8 Gender
  (0 male, 1 female, 255 both), u8 n parts: str ItemId, u8 Gender, u8 coloured, u8 r, g, b
usage: pack_extras.py [staging_dir] [assets_dir]
"""
import json, os, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db   # noqa: E402


def pick(db, name):
    """ItemRegistry.GetData(name), else fuzzyItemSearch: the first item type (objects first) whose internal name
    matches; (O)390 owns "Stone"."""
    r = db.resolve(name)
    if r:
        return db.qualify(name) or name
    if name == 'Stone':
        return '(O)390'
    for sid, o in db.data('Data/Objects').items():
        if o.get('Name') == name:
            return '(O)' + sid
    for sid, o in db.data('Data/BigCraftables').items():
        if o.get('Name') == name:
            return '(BC)' + sid
    raise SystemExit(f'pack_extras: no item named {name!r}')


def pack_orders(db):
    b = Bin('SSO1')
    orders = db.data('Data/SpecialOrders')
    b.u16(len(orders))
    for key, o in orders.items():
        b.str(key).str(o['Name']).str(o['Requester']).u8(o['Duration']).bool(o['Repeatable'])
        b.str(o.get('RequiredTags')).str(o.get('Condition')).str(o.get('OrderType') or '').str(o.get('SpecialRule') or '')
        b.str(o['Text']).str(o.get('ItemToRemoveOnEnd')).str(o.get('MailToRemoveOnEnd'))
        els = o.get('RandomizedElements') or []
        b.u8(len(els))
        for e in els:
            b.str(e['Name']).u8(len(e['Values']))
            for v in e['Values']:
                b.str(v.get('RequiredTags')).str(v['Value'])
                picks = []
                if v['Value'].startswith('PICK_ITEM'):
                    picks = [pick(db, s.strip()) for s in v['Value'][len('PICK_ITEM'):].split(',') if s.strip()]
                b.u8(len(picks))
                for p in picks:
                    b.str(p)
        b.u8(len(o['Objectives']))
        for x in o['Objectives']:
            b.str(x['Type'].strip()).str(x['Text']).str(x['RequiredCount']).strmap(x.get('Data'))
        b.u8(len(o['Rewards']))
        for x in o['Rewards']:
            b.str(x['Type'].strip()).strmap(x.get('Data'))
    return b.bytes()


def pack_desert(db):
    """The Desert Festival: who may keep a stall (in the order Utility.getAllVillagers meets them: by home, then by
    Data/Characters) with the days they have a schedule of their own, and Data/MakeoverOutfits."""
    from PIL import ImageColor
    b = Bin('SDF1')
    shops, homes = db.data('Data/Shops'), {k: i for i, k in enumerate(db.data('Data/Locations'))}
    who = []
    for i, (name, c) in enumerate(db.data('Data/Characters').items()):
        if 'DesertFestival_' + name not in shops:
            continue
        home = next((h['Location'] for h in c.get('Home') or [] if h['Id'] == 'Default'), '')
        sched = json.loads((db.root / 'Characters/schedules' / (name + '.json')).read_text(encoding='utf-8'))
        who.append((homes.get(home, 999), i, name, sum(1 << d for d in range(3) if f'DesertFestival_{d + 1}' in sched)))
    b.u8(len(who))
    for _, _, name, mask in sorted(who):
        b.str(name).u8(mask)
    outfits = db.data('Data/MakeoverOutfits')
    b.u16(len(outfits))
    sex = lambda g: 255 if g is None else g
    for o in outfits:
        parts = o['OutfitParts'] or []
        b.u8(sex(o.get('Gender'))).u8(len(parts))
        for x in parts:
            c = (x.get('Color') or '').split()   # Utility.StringToColor: "r g b", "#hex" or a colour's name
            c = [int(v) for v in c] if len(c) == 3 else list(ImageColor.getrgb(c[0].lower())[:3]) if c else []
            b.str(x['ItemId']).u8(sex(x.get('Gender'))).bool(len(c) == 3)
            for v in (c if len(c) == 3 else [0, 0, 0]):
                b.u8(v)
    return b.bytes()


def pack_critters(db):
    b = Bin('SCR1')
    trees = [(int(k), bool(v.get('AllowWoodpeckers'))) for k, v in db.data('Data/WildTrees').items() if k.isdigit()]
    b.u8(len(trees))
    for t, ok in trees:
        b.u8(t).bool(ok)
    return b.bytes()


# whole sheets packed under their own names (art("SpecialOrdersBoard")); unpack.py stages them into art/
SHEETS = ['LooseSprites/SpecialOrdersBoard', 'LooseSprites/emojis', 'LooseSprites/chatBox', 'LooseSprites/PrizeTicketMenu', 'LooseSprites/Cursors_1_6',
          'LooseSprites/swimShadow', 'Characters/raccoon', 'Characters/mrs_raccoon', 'LooseSprites/DesertRacers',
          'Characters/Assorted_Fishermen', 'Characters/Assorted_Fishermen_Winter']


def cut_sheets(stg, out):
    """Sheets that don't fit the GE's 512 as they are: Mr. Raccoon's page (cut as pack_bundles.py cuts JunimoNote) and the
    party's ring (three 263 px frames side by side -> their middle 256 px, two to a row; raccoon.c puts black round it)."""
    import tempfile
    from PIL import Image
    from pack_texture import pack_texture
    written = []
    with tempfile.TemporaryDirectory() as tmp:
        def put(im, name):
            t = Path(tmp) / f'{name}.png'
            im.save(t)
            written.extend(pack_texture(t, out) or [])
        im = Image.open(stg / 'art/LooseSprites/raccoon_bundle_menu.png').convert('RGBA')
        put(im.crop((320, 0, 640, 180)), 'raccoon_page')
        put(im.crop((0, 180, 640, 308)), 'raccoon_parts')
        im, o = Image.open(stg / 'art/LooseSprites/raccoon_circle_cutout.png').convert('RGBA'), Image.new('RGBA', (512, 512))
        for i in range(3):
            o.paste(im.crop((i * 263 + 3, 3, i * 263 + 259, 259)), (i % 2 * 256, i // 2 * 256))
        put(o, 'raccoon_circle_cutout')
        # the cook at work: 2 + 4 frames of 29 x 24
        put(Image.open(stg / 'maptex/desert_festival_tilesheet.png').convert('RGBA').crop((320, 280, 494, 304)), 'desert_fest_cook')
        for name in ('troutDerbyLetterBG', 'squidFestLetterBG'):   # as recut.py cuts letterBG
            put(Image.open(stg / f'art/LooseSprites/{name}.png').convert('RGBA').crop((0, 0, 320, 180)), name)
    return written


def pack(stg, out):
    stg, out = Path(stg), Path(out)
    db = Db(stg)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'orders.bin').write_bytes(pack_orders(db))
    (out / 'critters.bin').write_bytes(pack_critters(db))
    (out / 'desertfest.bin').write_bytes(pack_desert(db))
    written = [out / 'orders.bin', out / 'critters.bin', out / 'desertfest.bin']
    from pack_texture import pack_texture
    for rel in SHEETS:
        written += pack_texture(stg / 'art' / (rel + '.png'), out)
    return written + cut_sheets(stg, out)


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    w = pack(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')
    print(len(w), 'files')
