#!/usr/bin/env python3
"""Data/Bundles + Data/RandomBundles -> assets/bundles.bin (src/game/progress/bundles.c), and the Community Center's menu sheets.
Frame: ids.py Bin "BND1".

  u8 nstd x { str key ("Pantry/0"); str value }                     Data/Bundles, data order (the "Normal" bundles)
  u8 nareas x {                                                      Data/RandomBundles, data order
      str area; str keys;                                            AreaName, Keys ("13 14 15 16 17 19")
      u8 nsets x { u8 n x Bundle };                                  BundleSets
      u8 n x Bundle }                                                Bundles
  Bundle = { str name; i8 index; str sprite; u8 color; str items; i8 pick; i8 required; str reward; str display }

BundleGenerator runs in the game (its Random is seeded from the save's id), so only what it needs from the item registry
is done here, exactly as it would: every item entry of Items ("5 GQ Parsnip", "10 EggCategory", "1 182") becomes
"<ItemId> <stack> <quality>" (BundleGenerator.ParseItemString: Utility.fuzzyItemSearch over every item type's internal
names, (O)390 owning "Stone"; *Category = the Object category constant), keeping the "[a|b]" random tags around the
alternatives so ParseRandomTags draws the same numbers. Reward "30 Spring Seeds" becomes "O 495 30"
(Utility.getStandardDescriptionFromItem). display = NetWorldState.UpdateBundleDisplayNames' field 6: the Data/Bundles
entry of that name, else Strings/BundleNames, else the name. Color: BundleGenerator's switch.

Sheets (art() names): jnote_area / jnote_page = LooseSprites/JunimoNote's two 320x180 pages, jnote_parts = the rest of it
(y 180..308, so its rects are the source's minus 180 in y), bundlesprites = LooseSprites/BundleSprites,
jojacd = LooseSprites/JojaCDForm.
usage: pack_bundles.py [staging_dir] [assets_dir]"""
import json, re, sys
from functools import lru_cache
from pathlib import Path
from ids import Bin

COLORS = {'Red': 4, 'Blue': 5, 'Green': 0, 'Orange': 2, 'Purple': 1, 'Teal': 6, 'Yellow': 3}
QUALITY = {'NQ': 0, 'SQ': 1, 'GQ': 2, 'IQ': 3}
CATEGORIES = {'EggCategory': -5, 'MilkCategory': -6}   # StardewValley.Object constants the data names (FieldInfo lookup)


def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


@lru_cache(maxsize=None)
def fuzzy_format(v):
    """Utility.fuzzyCompare.FormatForFuzzySearch"""
    t = v.strip().lower().replace(' ', '')
    u = t
    for c in "()'.!?-":
        u = u.replace(c, '')
    return u or t


def fuzzy_compare(q, term):
    if q.strip() == term.strip():
        return 0
    a, b = fuzzy_format(q), fuzzy_format(term)
    if a == b:
        return 1
    if b.startswith(a):
        return 2
    if a in b:
        return 3
    return None


class Registry:
    """Utility.fuzzyItemSearch's name -> qualified id table, in ItemRegistry.ItemTypes order (first id wins a name)."""

    def __init__(self, data):
        self.names = {}
        def add(prefix, ids_names):
            for i, n in ids_names:
                self.names.setdefault(n, prefix + str(i))
        objects = load(data / 'Objects.json')
        self.objects = objects
        self.big = load(data / 'BigCraftables.json')
        add('(O)', ((k, v['Name']) for k, v in objects.items()))
        add('(BC)', ((k, v['Name']) for k, v in self.big.items()))
        add('(F)', ((k, v.split('/')[0]) for k, v in load(data / 'Furniture.json').items()))
        add('(W)', ((k, v['Name']) for k, v in load(data / 'Weapons.json').items()))
        add('(B)', ((k, v.split('/')[0]) for k, v in load(data / 'Boots.json').items()))
        add('(H)', ((k, v.split('/')[0]) for k, v in load(data / 'hats.json').items()))
        add('(M)', ((k, k) for k in load(data / 'Mannequins.json')))
        add('(P)', ((k, v['Name']) for k, v in load(data / 'Pants.json').items()))
        add('(S)', ((k, v['Name']) for k, v in load(data / 'Shirts.json').items()))
        add('(T)', ((k, v['Name']) for k, v in load(data / 'Tools.json').items()))
        add('(TR)', ((k, k) for k in load(data / 'Trinkets.json')))
        add('(WP)', [(0, 'Wallpaper')])
        add('(FL)', [(0, 'Flooring')])
        self.names['Stone'] = '(O)390'

    def search(self, q):
        """Utility.fuzzySearch: the first term with the best score"""
        best, got = None, None
        for term in self.names:
            s = fuzzy_compare(q, term)
            if s is not None and (best is None or s < best):
                best, got = s, term
        if got is None:
            raise ValueError(f'no item matches {q!r}')
        if best:
            print(f'pack_bundles: {q!r} -> {got!r} ({self.names[got]}, fuzzy score {best})')
        return self.names[got]


def split_qid(qid):
    m = re.fullmatch(r'\((\w+)\)(.+)', qid)
    return m[1], m[2]


def parse_item(entry, reg):
    """BundleGenerator.ParseItemString -> "<ItemId> <stack> <quality>" """
    a = entry.split()
    stack, i, quality = int(a[0]), 1, 0
    if a[i] in QUALITY:
        quality = QUALITY[a[i]]
        i += 1
    text = ' '.join(a[i:])
    if text[0].isdigit():
        return f'{text} {stack} {quality}'          # ItemRegistry.Create("(O)" + text) keeps the id as written
    if text.lower().endswith('category') and text in CATEGORIES:
        return f'{CATEGORIES[text]} {stack} 0'      # new Object(category) keeps quality 0
    _, item_id = split_qid(reg.search(text))
    return f'{item_id} {stack} {quality}'


def parse_items(items, reg):
    """every entry resolved; the random tags and the commas stay where they are"""
    out, pos = [], 0
    for m in re.finditer(r'\[([^\]]*)\]', items):
        out.append(items[pos:m.start()])
        if ',' in m[1]:
            raise ValueError(f'a comma inside a random tag would change ParseItemList: {items!r}')
        out.append('[' + '|'.join(parse_item(alt, reg) for alt in m[1].split('|')) + ']')
        pos = m.end()
    out.append(items[pos:])
    flat = ''.join(out)
    # resolve the entries outside the tags (each comma-separated part that has no tag)
    parts = []
    for p in flat.split(','):
        parts.append(p if '[' in p else parse_item(p, reg))
    return ','.join(parts)


def reward(text, reg):
    """BundleGenerator: a reward starting with a digit is fuzzy-searched and written as a standard description"""
    if not text or not text[0].isdigit():
        return text
    a = text.split()
    prefix, item_id = split_qid(reg.search(' '.join(a[1:])))
    if prefix == 'O':
        cat = reg.objects[item_id].get('Category') if item_id in reg.objects else None
        kind = 'R' if cat == -96 or reg.objects.get(item_id, {}).get('Type') == 'Ring' else 'O'
    else:
        kind = {'BC': 'BO', 'F': 'F', 'W': 'W', 'H': 'H', 'B': 'B', 'S': 'C', 'P': 'C'}.get(prefix, '')
    return f'{kind} {item_id} {int(a[0])}'


def pack(stg, out):
    data = Path(stg) / 'data/Data'
    std = load(data / 'Bundles.json')
    rnd = load(data / 'RandomBundles.json')
    names = load(Path(stg) / 'data/Strings/BundleNames.json')
    reg = Registry(data)

    def display(name):
        for v in std.values():
            f = v.split('/')
            if f[0] == name and len(f) > 6:
                return f[6]
        return names.get(name, name)

    b = Bin('BND1')
    b.u8(len(std))
    for k, v in std.items():
        b.str(k).str(v)

    def bundle(d):
        b.str(d['Name']).i8(d['Index']).str(d['Sprite']).u8(COLORS.get(d['Color'], 0)).str(parse_items(d['Items'], reg))
        b.i8(d['Pick']).i8(d['RequiredItems']).str(reward(d['Reward'], reg)).str(display(d['Name']))

    b.u8(len(rnd))
    for a in rnd:
        b.str(a['AreaName']).str(a['Keys'])
        b.u8(len(a['BundleSets']))
        for s in a['BundleSets']:
            b.u8(len(s['Bundles']))
            for d in s['Bundles']:
                bundle(d)
        b.u8(len(a['Bundles']))
        for d in a['Bundles']:
            bundle(d)
    Path(out).mkdir(parents=True, exist_ok=True)
    p = Path(out) / 'bundles.bin'
    p.write_bytes(b.bytes())
    written = [p]
    written += sheets(Path(stg), Path(out))
    return written


def sheets(stg, out):
    from PIL import Image
    from pack_texture import pack_texture
    import tempfile
    art = stg / 'art/LooseSprites'
    jobs = [('jnote_area', 'JunimoNote', (0, 0, 320, 180)), ('jnote_page', 'JunimoNote', (320, 0, 640, 180)),
            ('jnote_parts', 'JunimoNote', (0, 180, 640, 308)), ('bundlesprites', 'BundleSprites', None), ('jojacd', 'JojaCDForm', None)]
    written = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, src, box in jobs:
            f = art / f'{src}.png'
            im = Image.open(f).convert('RGBA')
            im = im.crop(box) if box else im
            t = Path(tmp) / f'{name}.png'
            im.save(t)
            written += pack_texture(t, out) or []
    return written


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    w = pack(sys.argv[1] if len(sys.argv) > 1 else root / 'tools/staging', sys.argv[2] if len(sys.argv) > 2 else root / 'assets')
    print('pack_bundles:', ', '.join(str(Path(x).name) for x in w))
