"""Items of a PC save -> items of the game (src/game/people/player.h, Item). A PC item is an XML element whose xsi:type says
what it is; here it becomes one Item with the numbers of tables.json."""
import json, struct
from pathlib import Path

TYPE = '{http://www.w3.org/2001/XMLSchema-instance}type'
NIL = '{http://www.w3.org/2001/XMLSchema-instance}nil'
T = json.loads((Path(__file__).resolve().parent / 'tables.json').read_text(encoding='utf-8'))
IDS = T['items']
(NONE, TOOL, OBJECT, BIGCRAFT, WEAPON, BOOTS, HAT, FURNITURE, RECIPE, SHIRT, PANTS, WALLPAPER, FLOORING, TRINKET, MANNEQUIN) = range(15)
KIND = {'O': OBJECT, 'BC': BIGCRAFT, 'W': WEAPON, 'B': BOOTS, 'H': HAT, 'F': FURNITURE, 'S': SHIRT, 'P': PANTS, 'WP': WALLPAPER,
        'FL': FLOORING, 'TR': TRINKET, 'M': MANNEQUIN}
(HOE, CAN, SCYTHE, AXE, PICKAXE, ROD, PAN, MILKPAIL, SHEARS, TRASHCAN, LANTERN, WAND) = range(12)
SCYTHES = {'47': 0, '53': 1, '66': 2}
SLINGSHOTS = ('32', '33', '34')
COMBINED_RING, WILD_HONEY, SPECIFIC_BAIT = '880', '340', 'SpecificBait'
RECIPES = T['crafting'] + T['cooking']


# ---- reading XML ----
def whole(s, default=0):
    try: return int(s)
    except (TypeError, ValueError):
        try: return int(float(s))
        except (TypeError, ValueError, OverflowError): return default


def text(e, name, default=''):
    """the text of a child; a net field may hold one more element (<state><int>1</int></state>)"""
    c = e.find(name) if e is not None else None
    if c is None: return default
    while len(c) == 1 and c.text is None or (len(c) == 1 and not c.text.strip()): c = c[0]
    return default if c.get(NIL) == 'true' or c.text is None else c.text


def number(e, name, default=0):
    return whole(text(e, name), default)


def real(e, name, default=0.0):
    try: x = float(text(e, name) or default)
    except ValueError: return default
    return x if abs(x) < 1e12 else default


def flag(e, name, default=False):
    s = text(e, name)
    return s.strip().lower() == 'true' if s else default


def child(e, name):
    """a child that is there and not nil"""
    c = e.find(name) if e is not None else None
    return None if c is None or c.get(NIL) == 'true' else c


def children(e, name):
    """the members of a list. The game writes some lists into an element of their own and others as one element for each member"""
    rows = [c for c in e.findall(name) if c.get(NIL) != 'true'] if e is not None else []
    if not rows: return []
    c = rows[0]
    if len(rows) > 1 or c.get(TYPE) or c.find('itemId') is not None or c.find('xmlKey') is not None or (not len(c) and (c.text or '').strip()): return rows
    return list(c)


def point(e, name):
    c = child(e, name)
    if c is not None and len(c) == 1 and c.find('X') is None: c = c[0]
    return (0.0, 0.0) if c is None else (real(c, 'X'), real(c, 'Y'))


def color(e, name):
    """(r, g, b) or None"""
    c = child(e, name)
    if c is not None and len(c) == 1: c = c[0]
    if c is None or not len(c): return None
    if c.find('R') is not None: return number(c, 'R') & 255, number(c, 'G') & 255, number(c, 'B') & 255
    p = number(c, 'PackedValue')
    return p & 255, p >> 8 & 255, p >> 16 & 255


def entries(c):
    """(key element, value element) of a serialized dictionary, wherever it is wrapped"""
    if c is None: return []
    out = []
    for i in c.findall('item') or [i for d in c for i in d.findall('item')]:
        k, v = i.find('key'), i.find('value')
        if k is not None and v is not None: out.append((k[0] if len(k) else k, v[0] if len(v) else v))
    return out


def pairs(e, name): return [(k.text, v) for k, v in entries(child(e, name)) if k.text]
def points(e, name): return [(whole(text(k, 'X'), -1), whole(text(k, 'Y'), -1), v) for k, v in entries(child(e, name)) if len(k)]


# ---- items ----
class Item:
    __slots__ = ('kind', 'id', 'quality', 'count', 'aux', 'aux2', 'aux3', 'ench', 'special', 'wild')

    def __init__(self, kind, id, quality=0, count=1, aux=0, aux2=0, aux3=0, ench=0, special=False, wild=False):
        self.kind, self.id, self.quality, self.count, self.aux, self.aux2, self.aux3 = kind, id, quality, count, aux, aux2, aux3
        self.ench, self.special, self.wild = ench, special, wild

    def pack(self, bag=False):
        """bag: the 36 slots of the bag write iridium as 4 (save.c), everything else as 3 (wobj.c wo_item_sync)"""
        q = self.quality
        if bag and self.kind != TOOL and q == 3: q = 4
        head = struct.pack('<BHBHHHH', self.kind | (128 if self.ench else 0), self.id, q | self.special << 6 | self.wild << 7,
                           self.count, self.aux, self.aux2, self.aux3)
        return head + bytes([self.ench]) if self.ench else head


def pack(it, bag=False):
    return it.pack(bag) if it else bytes(12) if bag else b'\0'


def clamp(v, lo, hi): return lo if v < lo else hi if v > hi else v


def rgb565(c): return (c[0] >> 3) << 11 | (c[1] >> 2) << 5 | c[2] >> 3


# enchant.c: what a tool's byte counts in, by the class names of the original
ON_TOOL = {HOE: ('ReachingTool', 'Generous', 'Archaeologist', 'EfficientTool', 'SwiftTool'), CAN: ('ReachingTool', 'Bottomless', 'EfficientTool'),
           AXE: ('Powerful', 'Shaving', 'EfficientTool', 'SwiftTool'), PICKAXE: ('Powerful', 'EfficientTool', 'SwiftTool'),
           ROD: ('Master', 'AutoHook', 'Preserving', 'EfficientTool'), PAN: ('ReachingTool', 'Generous', 'Archaeologist', 'Fisher')}
ON_WEAPON = ('Artful', 'BugKiller', 'Vampiric', 'Crusader', 'Haymaker')
PRIMARY = {'Artful': 1, 'BugKiller': 2, 'Crusader': 3, 'Vampiric': 4, 'Haymaker': 5, 'Magic': 6}               # combat.h ENCH_*
FORGE = {'Ruby': 0, 'Aquamarine': 1, 'Amethyst': 2, 'Emerald': 3, 'Jade': 4, 'Topaz': 5, 'GalaxySoul': 6}      # combat.h FORGE_*
INNATE = {'Attack': (0, 7), 'Crit': (3, 3), 'CritPower': (5, 7), 'Defense': (8, 3), 'Lightweight': (10, 7), 'SlimeSlayer': (13, 1), 'SlimeGatherer': (14, 1)}
SHOWN = {'expansive': 'ReachingTool', 'efficient': 'EfficientTool', 'swift': 'SwiftTool', 'bugkiller': 'BugKiller', 'autohook': 'AutoHook'}


def enchantments(e):
    return [((x.get(TYPE) or '').removesuffix('Enchantment'), number(x, 'level', 1)) for x in children(e, 'enchantments')]


def ench_byte(options, now, before):
    """the enchantment and the two before it, three digits to the base of 6; a weapon's own is kept elsewhere"""
    place = lambda n: options.index(n) + 1 if n in options else 0
    old = [SHOWN.get(''.join(c for c in s.lower() if c.isalpha()), s.replace(' ', '').replace('-', '')) for s in before[:2]] + ['', '']
    return place(now) + 6 * place(old[0]) + 36 * place(old[1])


def before(e): return [x.text or '' for x in children(e, 'previousEnchantments')]


def object_id(s):
    """'(O)24', '24' or 'Moss' -> the number of an object, 0 for none"""
    return IDS['O'].get((s or '').removeprefix('(O)'), 0)


def tool(e, sid):
    known = T['tools'].get(sid)
    if known: cls, level = known
    else:
        cls = {'Hoe': HOE, 'WateringCan': CAN, 'Axe': AXE, 'Pickaxe': PICKAXE, 'FishingRod': ROD, 'Pan': PAN, 'MilkPail': MILKPAIL,
               'Shears': SHEARS, 'Wand': WAND}.get(e.get(TYPE), -1)
        level = clamp(number(e, 'upgradeLevel'), 1 if cls == PAN else 0, 4)
    if cls not in (HOE, CAN, AXE, PICKAXE, ROD, PAN, MILKPAIL, SHEARS, WAND): return None
    it = Item(TOOL, cls, clamp(level, 0, 4), 1)
    if cls in ON_TOOL:
        now = [n for n, _ in enchantments(e) if n in ON_TOOL[cls]]
        it.ench = ench_byte(ON_TOOL[cls], now[0] if now else '', before(e))
    if cls == ROD: rod(it, children(e, 'attachments'))
    return it


def rod(it, slots):
    """fishing.h: aux the bait, aux2 how many (bit 15: Specific Bait, aux is its fish), aux3 a byte for each tackle"""
    for i, a in enumerate(slots[:3]):
        if a.get(NIL) == 'true': continue
        sid = text(a, 'itemId')
        if i == 0:
            fish = sid == SPECIFIC_BAIT and object_id(text(a, 'preservedParentSheetIndex'))
            it.aux = fish or object_id(sid)
            it.aux2 = clamp(number(a, 'stack', 1), 1, 999) | (0x8000 if fish else 0) if it.aux else 0
        elif sid in T['tackle']:
            it.aux3 |= (1 + T['tackle'].index(sid) * 20 + clamp(number(a, 'uses'), 0, 19)) << 8 * (i - 1)


def weapon(e, sid):
    if sid in SCYTHES: return Item(TOOL, SCYTHE, SCYTHES[sid])
    if sid not in IDS['W']: return None
    it = Item(WEAPON, IDS['W'][sid])
    if sid in SLINGSHOTS:
        ammo = [a for a in children(e, 'attachments') if a.get(NIL) != 'true']
        if ammo and object_id(text(ammo[0], 'itemId')):
            it.aux, it.aux2 = object_id(text(ammo[0], 'itemId')), clamp(number(ammo[0], 'stack', 1), 1, 999)
        return it
    now = ''
    levels = dict.fromkeys(FORGE, 0)
    for name, level in enchantments(e):
        if name in PRIMARY: now = name
        elif name in FORGE: levels[name] = clamp(levels[name] + max(level, 1), 0, 3)
        elif name in INNATE: it.aux |= clamp(level, 0, INNATE[name][1]) << INNATE[name][0]
        elif name == 'WeaponSpeed': it.aux3 |= clamp(level, 0, 31) << 8
        elif name == 'Diamond': it.aux2 |= clamp(1 + sum(v for k, v in levels.items() if k != 'GalaxySoul'), 1, 3) << 14
    for name, level in levels.items(): it.aux2 |= level << 2 * FORGE[name]
    it.aux3 |= PRIMARY.get(now, 0)
    it.ench = ench_byte(ON_WEAPON, '', before(e))
    look = IDS['W'].get(text(e, 'appearance').removeprefix('(W)'))
    if look is not None and look <= 126: it.aux3 |= (look + 1 & 15) << 4 | (look + 1) >> 4 << 13
    return it


def thing(e, sid):
    """an Object: an object or a big craftable"""
    count = clamp(number(e, 'stack', 1), 1, 999)
    if flag(e, 'isRecipe'):
        name = text(e, 'name').removesuffix(' Recipe')
        for n in (name, {'Cheese Cauliflower': 'Cheese Cauli.', 'Dish O\' The Sea': "Dish o' The Sea"}.get(name, name)):
            if n in RECIPES: return Item(RECIPE, RECIPES.index(n), 0, 1)
        return None
    if flag(e, 'bigCraftable'):
        return Item(BIGCRAFT, IDS['BC'][sid], 0, count) if sid in IDS['BC'] else None
    if sid not in IDS['O']: return None
    q = number(e, 'quality')
    it = Item(OBJECT, IDS['O'][sid], 3 if q >= 3 else max(q, 0), count, wild=flag(e, 'isSpawnedObject'))
    if e.get(TYPE) == 'CombinedRing' or sid == COMBINED_RING:
        rings = [object_id(text(r, 'itemId')) for r in children(e, 'combinedRings')]
        if len(rings) != 2 or not all(rings): return None
        it.aux, it.aux2 = rings
        return it
    preserve, of, price = text(e, 'preserve'), text(e, 'preservedParentSheetIndex'), clamp(number(e, 'price'), 0, 65535)
    if preserve and of not in ('', '0', '-1'): it.aux = object_id(of)
    elif T['category'].get(sid) == -22: it.aux = clamp(number(e, 'uses'), 0, 19)
    if sid == WILD_HONEY and not it.aux: it.aux2 = price if preserve else 0         # iqhost.c: honey of no flower has its price as the mark
    elif price != T['price'][sid]: it.aux2 = price
    if e.get(TYPE) == 'ColoredObject':
        c = color(e, 'color')
        if c: it.aux3 = rgb565(c)
    elif text(e, 'orderData') == 'QI_COOKING': it.aux3 = 0x51C0                                                   # SO_FRESH_MARK
    return it


def clothing(e, sid):
    kind = 'P' if text(e, 'clothesType').upper() == 'PANTS' else 'S'
    if sid not in IDS[kind]: kind = 'S' if kind == 'P' else 'P'
    if sid not in IDS[kind]: return None
    it = Item(KIND[kind], IDS[kind][sid])
    dye, own = T['clothes'][kind][sid]
    c = color(e, 'clothesColor')
    if dye and c and list(c) != own: it.aux, it.aux2 = c[0] | c[1] << 8, 0xFF00 | c[2]
    return it


def cactus(e):
    """furn_store.h: a cactus is its three parts"""
    return 1 + clamp(number(e, 'topIndex'), 0, 23) + 24 * (clamp(number(e, 'middleIndex'), 0, 23) + 24 * clamp(number(e, 'bottomIndex'), 0, 15))


def turned(e):
    """Furniture.currentRotation; some old saves have it below 0"""
    n = number(e, 'rotations', 1)
    r = number(e, 'currentRotation') % 4
    return 0 if n <= 1 else (r // 2) * 2 if n == 2 else r


def furniture(e, sid, store):
    if sid not in IDS['F']: return None
    it = Item(FURNITURE, IDS['F'][sid], aux=turned(e))
    if e.get(TYPE) == 'RandomizedPlantFurniture': it.aux3 = cactus(e)
    inside = children(e, 'heldItems')
    if inside and store: it.aux2 = store(inside)
    return it


# what an element holds when it does not say so: the type its field has in the game
DECLARED = {'boots': 'Boots', 'hat': 'Hat', 'shirtItem': 'Clothing', 'pantsItem': 'Clothing', 'shirt': 'Clothing', 'pants': 'Clothing', 'trinketItem': 'Trinket', 'trinketItems': 'Trinket',
            'furniture': 'Furniture', 'chest': 'Chest'}


def make(e, store=None):
    """the Item of an XML element, None for an empty slot. ValueError: something the port does not have. store(list of
    elements) -> the box of a dresser or fish tank that is carried with its contents."""
    if e is None or e.get(NIL) == 'true': return None
    if len(e) == 1 and e[0].tag in ('Item', 'Object', *DECLARED.values()): return make(e[0], store)       # <output><Item .../></output>
    if not len(e) and not e.get(TYPE): return None
    typ, sid = e.get(TYPE) or DECLARED.get(e.tag) or (e.tag if e.tag in DECLARED.values() else 'Object'), text(e, 'itemId')
    if typ in ('Hoe', 'WateringCan', 'Axe', 'Pickaxe', 'FishingRod', 'Pan', 'MilkPail', 'Shears', 'Wand', 'GenericTool', 'Lantern', 'Raft'): it = tool(e, sid)
    elif typ in ('MeleeWeapon', 'Slingshot'): it = weapon(e, sid)
    elif typ == 'Boots':
        it = Item(BOOTS, IDS['B'][sid], aux=IDS['B'].get(text(e, 'appliedBootSheetIndex'), 0)) if sid in IDS['B'] else None
    elif typ == 'Hat': it = Item(HAT, IDS['H'][sid]) if sid in IDS['H'] else None
    elif typ == 'Clothing': it = clothing(e, sid)
    elif typ == 'Wallpaper':
        k = 'FL' if flag(e, 'isFloor') else 'WP'
        own = text(e, 'sourceTexture')
        key = sid if sid in IDS[k] else f"{own}:{number(e, 'parentSheetIndex')}" if own else str(number(e, 'parentSheetIndex'))
        it = Item(KIND[k], IDS[k][key]) if key in IDS[k] else None
    elif typ == 'Trinket': it = trinket(e, sid)
    elif typ == 'Mannequin': it = Item(MANNEQUIN, IDS['M'][sid]) if sid in IDS['M'] else None
    elif typ.endswith('Furniture') or typ in ('Furniture', 'TV'): it = furniture(e, sid, store)
    else: it = thing(e, sid)
    if it is None: raise ValueError(text(e, 'name') or sid or typ)
    if flag(e, 'specialItem'): it.special = True
    return it


def trinket(e, sid):
    """trinket.c: the seed all its numbers come from; what the Parrot Egg's level depended on is kept beside it"""
    if sid not in IDS['TR']: return None
    seed = number(e, 'generationSeed')
    seed = seed if 0 <= seed < 9999999 else seed % 9999999
    it = Item(TRINKET, IDS['TR'][sid], aux=seed & 0xFFFF, aux2=seed >> 16, aux3=0x8000)
    shown = ''.join(e.find('displayNameOverrideTemplate').itertext()) if e.find('displayNameOverrideTemplate') is not None else ''
    it.aux3 |= ('Perfect' in shown and 1 or 'Rapid' in shown and 2 or 'Heavy' in shown and 3) << 4
    if sid == 'ParrotEgg':
        nums = [n for n in (whole(x.text) for x in children(e, 'descriptionSubstitutionTemplates')) if n > 0]        # the level, then a text
        if nums: it.aux3 |= clamp(nums[-1] - 1, 0, 3)
    return it
