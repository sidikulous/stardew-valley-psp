#!/usr/bin/env python3
"""Shared item database for the v2 data packers: 1.6 qualified item ids -> (kind, u16 id), English text
resolution, and every item's static context tags. Reads staging/data/ (tools/unpack/unpack.py output).

Kinds (src/game/people/player.h IT_*): IT_NONE 0, IT_TOOL 1, IT_OBJECT 2, IT_BIGCRAFT 3, IT_WEAPON 4, IT_BOOTS 5,
IT_HAT 6, IT_FURNITURE 7, IT_RECIPE 8, IT_SHIRT 9, IT_PANTS 10. Prefixes: (T) tool, (O) object, (BC) big craftable, (W) weapon,
(B) boots, (H) hat, (F) furniture, (S) shirt, (P) pants. (TR)/(WP)/(FL)/(M) (trinkets, wallpaper,
flooring, mannequins) have no v2 kind: resolve() returns None for them and packers keep the raw string.

u16 ids per kind:
  numeric data keys ("388")        -> int as-is (all < 0x8000 in 1.6)
  string data keys ("CarrotSeeds") -> 0x8000 + k. Objects: k over sorted(the Data/Crops seed/harvest string ids)
                                      first, then sorted(the remaining string ids) -- the exact order
                                      pack_crops.py + v1 pack_objects.py produced, so objects.ids.json (and every
                                      save holding those ids) stays put. Other kinds: k over sorted(string keys).
  (T) tools                        -> TOOL_* by ClassName (player.h order), level -> Item.quality:
     HOE 0 CAN 1 SCYTHE 2 AXE 3 PICKAXE 4 ROD 5 PAN 6 MILKPAIL 7 SHEARS 8; data-only tools past player.h
     TOOL_ALL: TRASHCAN 9 (GenericTool trash-can upgrades), LANTERN 10, WAND 11 (Return Scepter).
     Level = Data/Tools UpgradeLevel (rods 0 bamboo..4 advanced iridium; Pan's base row is level 1),
     -1 (MilkPail/Shears/Lantern/Wand) -> 0. The scythes are 1.6 MeleeWeapons (W)47/53/66 (MeleeWeapon.IsScythe):
     resolve() keeps them IT_WEAPON (data truth); SCYTHE_LEVEL maps them to TOOL_SCYTHE levels if the game wants.
  IT_RECIPE                        -> index into the recipe table (pack_recipes.py): Data/CraftingRecipes in
                                      data order, then Data/CookingRecipes in data order.
Unqualified ids resolve like ItemRegistry: the first kind, in ItemRegistry.ItemTypes order
(O, BC, F, W, B, H, M, P, S, T, TR, WP, FL), whose data has that key.
"""
import json, re
from pathlib import Path

IT_NONE, IT_TOOL, IT_OBJECT, IT_BIGCRAFT, IT_WEAPON, IT_BOOTS, IT_HAT, IT_FURNITURE, IT_RECIPE, IT_SHIRT, IT_PANTS = range(11)
PREFIX = {'(T)': IT_TOOL, '(O)': IT_OBJECT, '(BC)': IT_BIGCRAFT, '(W)': IT_WEAPON, '(B)': IT_BOOTS,
          '(H)': IT_HAT, '(F)': IT_FURNITURE, '(S)': IT_SHIRT, '(P)': IT_PANTS}
KIND_PREFIX = {v: k for k, v in PREFIX.items()}
REGISTRY_ORDER = ['(O)', '(BC)', '(F)', '(W)', '(B)', '(H)', '(M)', '(P)', '(S)', '(T)', '(TR)', '(WP)', '(FL)']
(TOOL_HOE, TOOL_CAN, TOOL_SCYTHE, TOOL_AXE, TOOL_PICKAXE, TOOL_ROD, TOOL_PAN, TOOL_MILKPAIL, TOOL_SHEARS,
 TOOL_TRASHCAN, TOOL_LANTERN, TOOL_WAND) = range(12)
TOOL_CLASS = {'Hoe': TOOL_HOE, 'WateringCan': TOOL_CAN, 'Axe': TOOL_AXE, 'Pickaxe': TOOL_PICKAXE,
              'FishingRod': TOOL_ROD, 'Pan': TOOL_PAN, 'MilkPail': TOOL_MILKPAIL, 'Shears': TOOL_SHEARS,
              'GenericTool': TOOL_TRASHCAN, 'Lantern': TOOL_LANTERN, 'Wand': TOOL_WAND}
SCYTHE_LEVEL = {'47': 0, '53': 1, '66': 2}      # MeleeWeapon.IsScythe ids: Scythe, Golden, Iridium
STRING_ID_BASE = 0x8000

# ItemContextTagManager.GetBaseContextTags category switch (1.6.15)
CATEGORY_TAG = {
    -26: 'category_artisan_goods', -21: 'category_bait', -9: 'category_big_craftable', -97: 'category_boots',
    -100: 'category_clothing', -7: 'category_cooking', -8: 'category_crafting', -5: 'category_egg',
    -29: 'category_equipment', -19: 'category_fertilizer', -4: 'category_fish', -80: 'category_flowers',
    -79: 'category_fruits', -24: 'category_furniture', -2: 'category_gem', -81: 'category_greens',
    -95: 'category_hat', -25: 'category_ingredients', -20: 'category_junk', -999: 'category_litter',
    -14: 'category_meat', -6: 'category_milk', -12: 'category_minerals', -28: 'category_monster_loot',
    -96: 'category_ring', -74: 'category_seeds', -23: 'category_sell_at_fish_shop', -27: 'category_syrup',
    -22: 'category_tackle', -99: 'category_tool', -75: 'category_vegetable', -98: 'category_weapon',
    -17: 'category_sell_at_pierres', -18: 'category_sell_at_pierres_and_marnies', -15: 'category_metal_resources',
    -16: 'category_building_resources', -101: 'category_trinket'}
# Item._PopulateContextTags / Object._PopulateContextTags: per-instance tags (quality, preserve). Never
# static; items.c derives them from the instance. Listed so the tag table always has ids for them.
INSTANCE_TAGS = ['quality_none', 'quality_silver', 'quality_gold', 'quality_iridium', 'quality_qi',
                 'honey_item', 'jelly_item', 'juice_item', 'wine_item', 'pickle_item']
# Tags the 1.6 C# tests by literal (grep of HasContextTag/HasBaseTag/DoesTagMatch over the decompile): kept
# in the table even when no data file mentions them.
CODE_TAGS = ['forage_item', 'color_prismatic', 'use_reverse_name_for_sorting', 'torch_item', 'swappable_chest',
             'sign_item', 'ginger_item', 'fish_talk_rude', 'counts_as_fish_catch', 'book_item', 'tapper_item',
             'prevent_loss_on_death', 'placeable', 'not_placeable', 'not_museum_donatable', 'museum_donatable',
             'mayo_item', 'item_type_ring', 'item_type_minerals', 'item_type_arch', 'item_lucky_purple_shorts',
             'island', 'geode_crusher_ignored', 'fish_upright', 'fish_talk_stiff', 'fish_talk_demanding',
             'fish_pond_ignore', 'fish_legendary', 'fish_carnivorous', 'dye_strong', 'dye_medium', 'crow_scare']
FURNITURE_TYPE = {'chair': 0, 'bench': 1, 'couch': 2, 'armchair': 3, 'dresser': 4, 'long table': 5, 'painting': 6,
                  'lamp': 7, 'decor': 8, 'bookcase': 10, 'table': 11, 'rug': 12, 'window': 13, 'fireplace': 14,
                  'torch': 16, 'sconce': 17}


def sanitize_tag(t):
    """ItemContextTagManager.SanitizeContextTag; tags compare OrdinalIgnoreCase, so also lower()."""
    return t.strip().lower().replace(' ', '_').replace("'", '')


def furniture_type(name):
    """Furniture.getTypeNumberFromName"""
    return 15 if name.lower().startswith('bed') else FURNITURE_TYPE.get(name.lower(), 9)


def norm_texture(t):
    """'TileSheets\\\\furniture_3' / 'TileSheets/weapons' -> 'TileSheets/furniture_3'; None/'' -> None"""
    return re.sub(r'[\\/]+', '/', t) if t else None


def split_quote_aware(s, delim):
    """ArgUtility.SplitQuoteAware(s, delim, RemoveEmptyEntries|TrimEntries, keepQuotesAndEscapes: true)"""
    out, cur, q, i = [], '', False, 0
    while i < len(s):
        c = s[i]
        if c == '\\' and i + 1 < len(s) and s[i + 1] == '"':
            cur += s[i:i + 2]; i += 2; continue
        if c == '"':
            q = not q
        if c == delim and not q:
            out.append(cur); cur = ''
        else:
            cur += c
        i += 1
    out.append(cur)
    return [p.strip() for p in out if p.strip()]


def split_query(s):
    """ArgUtility.SplitBySpaceQuoteAware: quotes group and are removed, \\" is a literal quote"""
    out, cur, q, i, any_ = [], '', False, 0, False
    while i < len(s):
        c = s[i]
        if c == '\\' and i + 1 < len(s) and s[i + 1] == '"':
            cur += '"'; i += 2; any_ = True; continue
        if c == '"':
            q = not q; any_ = True
        elif c == ' ' and not q:
            if cur or any_: out.append(cur)
            cur, any_ = '', False
        else:
            cur += c; any_ = True
        i += 1
    if cur or any_: out.append(cur)
    return [p for p in out if p != '']


def gsq_keys(cond):
    """every query key ('!' stripped, upper) in a GameStateQuery string, recursing into ANY"""
    keys = []
    for part in split_quote_aware(cond or '', ','):
        q = split_query(part)
        if not q: continue
        k = q[0].lstrip('!').upper()
        keys.append(k)
        if k == 'ANY':
            for sub in q[1:]: keys += gsq_keys(sub)
    return keys


class Db:
    """All item tables of one staging dir, in data order. rows(kind) -> list of dict:
    sid (data key), id (u16), name (internal), display (English), desc, category (parsed, i.e. as
    ParsedItemData.Category), type (ObjectType or None), price, sprite, texture, stack, raw (data entry),
    tags (sorted base context tags, lowercase)."""

    def __init__(self, staging):
        self.root = Path(staging) / 'data'
        self._cache, self._ids, self._rows = {}, {}, {}

    def data(self, rel):
        """'Data/Objects' -> parsed staging/data/Data/Objects.json (cached; JSON text keeps XNB entry order)"""
        rel = norm_texture(rel)
        if rel not in self._cache:
            p = self.root / (rel + '.json')
            self._cache[rel] = json.loads(p.read_text(encoding='utf-8'))
        return self._cache[rel]

    # ---- text -------------------------------------------------------------------------------------------
    def load_string(self, path_key, args=()):
        """Game1.content.LoadString("Strings\\Objects:Key", args): English string with {n} substituted"""
        asset, key = path_key.rsplit(':', 1)
        s = self.data(asset)[key]
        return re.sub(r'\{(\d+)\}', lambda m: str(args[int(m.group(1))]) if int(m.group(1)) < len(args) else m.group(0), s)

    def text(self, s):
        """TokenParser.ParseText for the static tokens ([LocalizedText ...], [EscapedText ...]). Runtime tokens
        ([SuggestedItem], [DayOfMonth], ...) stay literal, with their arguments resolved."""
        if s is None:
            return None
        out, i = '', 0
        while i < len(s):
            if s[i] == '[':
                j, d = i, 0
                while j < len(s):
                    d += s[j] == '['; d -= s[j] == ']'
                    if d == 0: break
                    j += 1
                if j < len(s):
                    out += self._token(s[i + 1:j]); i = j + 1; continue
            out += s[i]; i += 1
        return out.replace('\\n', '\n') if '[' in s else out

    def _token(self, inner):
        parts, cur, d = [], '', 0
        for c in inner:
            d += c == '['; d -= c == ']'
            if c == ' ' and d == 0:
                parts.append(cur); cur = ''
            else:
                cur += c
        parts.append(cur)
        name, args = parts[0], [self.text(a) for a in parts[1:] if a != '']
        if name.lower() == 'localizedtext':
            return self.load_string(args[0], args[1:])
        if name.lower() == 'escapedtext':
            return ' '.join(args)
        return '[' + ' '.join([name] + args) + ']'

    # ---- ids --------------------------------------------------------------------------------------------
    SHEETS = {IT_OBJECT: 'Data/Objects', IT_BIGCRAFT: 'Data/BigCraftables', IT_WEAPON: 'Data/Weapons',
              IT_BOOTS: 'Data/Boots', IT_HAT: 'Data/hats', IT_FURNITURE: 'Data/Furniture', IT_TOOL: 'Data/Tools',
              IT_SHIRT: 'Data/Shirts', IT_PANTS: 'Data/Pants'}

    def idmap(self, kind):
        """data key -> u16 id for one kind (see module doc)"""
        if kind in self._ids:
            return self._ids[kind]
        keys = list(self.data(self.SHEETS[kind]))
        m = {}
        if kind == IT_TOOL:
            for k, t in self.data('Data/Tools').items():
                m[k] = TOOL_CLASS[t['ClassName']]
        else:
            strs = sorted(k for k in keys if not k.isdigit())
            if kind == IT_OBJECT:
                fixed = sorted({i for sid, c in self.data('Data/Crops').items() for i in (sid, c.get('HarvestItemId'))
                                if i and not i.isdigit()})
                strs = fixed + [s for s in strs if s not in fixed]
            for k in keys:
                if k.isdigit():
                    if int(k) >= STRING_ID_BASE: raise ValueError(f'{kind}:{k} numeric id >= 0x8000')
                    m[k] = int(k)
            for n, s in enumerate(strs):
                m[s] = STRING_ID_BASE + n
        self._ids[kind] = m
        return m

    def recipe_names(self):
        return list(self.data('Data/CraftingRecipes')) + list(self.data('Data/CookingRecipes'))

    def resolve(self, qid):
        """qualified or unqualified item id -> (kind, u16 id); None for kinds v2 has no table for, or unknown"""
        if qid is None:
            return None
        qid = qid.strip()
        m = re.match(r'^(\([A-Z]+\))(.*)$', qid)
        if m:
            p, local = m.group(1), m.group(2)
            if p not in PREFIX:
                return None
            ids = self.idmap(PREFIX[p])
            return (PREFIX[p], ids[local]) if local in ids else None
        q = self.qualify(qid)
        return self.resolve(q) if q else None

    def qualify(self, qid):
        """ItemRegistry.QualifyItemId: '(O)388' for '388', the input for an already qualified id, None if unknown"""
        if qid is None: return None
        if qid.startswith('('): return qid
        for p in REGISTRY_ORDER:
            keys = self.idmap(PREFIX[p]) if p in PREFIX else self.other_keys(p)
            if qid in keys: return p + qid
        return None

    def other_keys(self, prefix):
        f = {'(M)': 'Data/Mannequins', '(TR)': 'Data/Trinkets'}.get(prefix)
        if f: return self.data(f)
        if prefix in ('(WP)', '(FL)'):
            return self._wallpaper_flooring(prefix)
        return {}

    def _wallpaper_flooring(self, prefix):
        """WallpaperDataDefinition/FlooringDataDefinition ids: numeric 0..111 / 0..55 from the vanilla sheets plus
        Data/AdditionalWallpaperFlooring '<Id>:<index>' entries"""
        key = prefix
        if key not in self._ids:
            s = {str(i): 1 for i in range(112 if prefix == '(WP)' else 56)}
            for e in self.data('Data/AdditionalWallpaperFlooring'):
                if bool(e['IsFlooring']) == (prefix == '(FL)'):
                    for i in range(e['Count']): s[f'{e["Id"]}:{i}'] = 1
            self._ids[key] = s
        return self._ids[key]

    def tool_level(self, qid):
        """Item.quality for a (T) id: Data/Tools UpgradeLevel, -1 -> 0"""
        t = self.data('Data/Tools')[qid[3:] if qid.startswith('(T)') else qid]
        return max(0, t['UpgradeLevel'])

    # ---- rows -------------------------------------------------------------------------------------------
    ITEM_KINDS = (IT_TOOL, IT_OBJECT, IT_BIGCRAFT, IT_WEAPON, IT_BOOTS, IT_HAT, IT_FURNITURE, IT_SHIRT, IT_PANTS)

    def rows(self, kind):
        if kind in self._rows:
            return self._rows[kind]
        ids, sheet = self.idmap(kind), self.data(self.SHEETS[kind])
        fill = {IT_OBJECT: self._row_o, IT_BIGCRAFT: self._row_bc, IT_WEAPON: self._row_w, IT_BOOTS: self._row_b,
                IT_HAT: self._row_h, IT_FURNITURE: self._row_f, IT_TOOL: self._row_t, IT_SHIRT: self._row_c, IT_PANTS: self._row_c}[kind]
        rows = []
        for order, (sid, raw) in enumerate(sheet.items()):
            r = dict(sid=sid, id=ids[sid], raw=raw, order=order)
            fill(r, raw)
            rows.append(r)
        for r in rows:
            r['tags'] = sorted(self._base_tags(kind, r))
        self._rows[kind] = rows
        return rows

    def row(self, kind, sid):
        for r in self.rows(kind):
            if r['sid'] == sid: return r
        raise KeyError(f'{kind}:{sid}')

    def _row_o(self, r, o):
        cat = -96 if o['Category'] == 0 and o['Type'] == 'Ring' else o['Category']   # ObjectDataDefinition.GetData
        r.update(name=o['Name'], display=self.text(o['DisplayName']), desc=self.text(o['Description']), category=cat,
                 type=o['Type'], price=o['Price'], sprite=o['SpriteIndex'],
                 texture=norm_texture(o['Texture']) or 'Maps/springobjects',
                 stack=1 if r['sid'] in ('79', '842', '911') or cat == -22 else 999)   # Object.maximumStackSize

    def _row_bc(self, r, o):
        r.update(name=o['Name'], display=self.text(o['DisplayName']), desc=self.text(o['Description']), category=-9,
                 type='Crafting', price=o['Price'], sprite=o['SpriteIndex'],
                 texture=norm_texture(o['Texture']) or 'TileSheets/Craftables', stack=999)

    def _row_w(self, r, o):
        r.update(name=o['Name'], display=self.text(o['DisplayName']), desc=self.text(o['Description']),
                 category=-99 if r['sid'] in SCYTHE_LEVEL else -98, type=None, price=-1, sprite=o['SpriteIndex'],
                 texture=norm_texture(o['Texture']), stack=1)

    def _row_b(self, r, s):
        f = s.split('/')
        spr = int(f[8]) if len(f) > 8 and f[8] and int(f[8]) > -1 else int(r['sid'])
        r.update(name=f[0], display=self.text(f[6]) if len(f) > 6 else f[0], desc=self.text(f[1]), category=-97,
                 type=None, price=int(f[2]), sprite=spr, stack=1,
                 texture=norm_texture(f[9]) if len(f) > 9 and f[9] else 'Maps/springobjects')

    def _row_h(self, r, s):
        f = s.split('/')
        spr = int(f[6]) if len(f) > 6 and f[6] and int(f[6]) > -1 else (int(r['sid']) if r['sid'].isdigit() else -1)
        r.update(name=f[0], display=self.text(f[5]) if len(f) > 5 else f[0], desc=self.text(f[1]), category=-95,
                 type=None, price=-1, sprite=spr, stack=1,
                 texture=norm_texture(f[7]) if len(f) > 7 and f[7] else 'Characters/Farmer/hats')

    def _row_f(self, r, s):
        f = s.split('/')
        spr = int(f[8]) if len(f) > 8 and f[8] and int(f[8]) > -1 else (int(r['sid']) if r['sid'].isdigit() else -1)
        ftype = furniture_type(f[1])
        pr = int(f[6]) if len(f) > 6 and re.fullmatch(r'-?\d+', f[6]) else -1
        if pr < 0:      # Furniture.placementRestriction default
            pr = 0 if 'TV' in f[0] else 2 if ftype in (11, 5, 1, 0, 8, 16) else 0
        special = {'TrashCatalogue': 'Strings\\1_6_Strings:TrashCatalogueDescription',
                   'RetroCatalogue': 'Strings\\1_6_Strings:RetroCatalogueDescription',
                   'JunimoCatalogue': 'Strings\\1_6_Strings:JunimoCatalogueDescription',
                   'WizardCatalogue': 'Strings\\1_6_Strings:WizardCatalogueDescription',
                   'JojaCatalogue': 'Strings\\1_6_Strings:JojaCatalogueDescription',
                   '1308': 'Strings\\Objects:CatalogueDescription', '1226': 'Strings\\Objects:FurnitureCatalogueDescription'}
        desc = special.get(r['sid']) or ('Strings\\StringsFromCSFiles:' + {0: 'Furniture_NotOutdoors',
               1: 'Furniture_Outdoors_Description', 2: 'Furniture_Decoration_Description'}.get(pr, 'Furniture.cs.12623'))
        size = lambda v: tuple(int(x) for x in v.split()) if v and v.strip() != '-1' else (-1, -1)
        r.update(name=f[0], display=self.text(f[7]) if len(f) > 7 else f[0], desc=self.load_string(desc), category=-24,
                 type=None, price=int(f[5]), sprite=spr, stack=1,
                 texture=norm_texture(f[9]) if len(f) > 9 and f[9] else 'TileSheets/furniture',
                 ftype=ftype, sheet_size=size(f[2]), bbox=size(f[3]), rotations=int(f[4]), placement=pr,
                 off_limits=len(f) > 10 and f[10].lower() == 'true')

    def _row_c(self, r, c):   # Clothing.LoadData
        desc = self.text(c['Description']) + ('\n\n' + self.load_string('Strings\\UI:Clothes_Dyeable') if c['CanBeDyed'] else '')
        r.update(name=c['Name'], display=self.text(c['DisplayName']), desc=desc, category=-100, type=None, price=c['Price'],
                 sprite=c['SpriteIndex'], stack=1,
                 texture=norm_texture(c['Texture']) or 'Characters/Farmer/' + ('shirts' if 'HasSleeves' in c else 'pants'))

    def _row_t(self, r, t):
        r.update(name=r['sid'], display=self.text(t['DisplayName']), desc=self.text(t['Description']), category=-99,
                 type=None, price=t['SalePrice'], stack=1, texture=norm_texture(t['Texture']),
                 sprite=t['MenuSpriteIndex'] if t['MenuSpriteIndex'] > -1 else t['SpriteIndex'])

    def _base_tags(self, kind, r):
        """ItemContextTagManager.GetBaseContextTags (1.6.15), lowercase"""
        p, sid, raw = KIND_PREFIX[kind], r['sid'], r['raw']
        tags = {sanitize_tag('id_' + p + sid)}
        desc = {IT_OBJECT: 'O', IT_BIGCRAFT: 'BO', IT_WEAPON: 'W', IT_BOOTS: 'B', IT_HAT: 'H', IT_FURNITURE: 'F',
                IT_SHIRT: 'C', IT_PANTS: 'C'}.get(kind)
        if desc:
            tags.add(sanitize_tag(f'id_{desc}_{sid}'))
        if kind == IT_BIGCRAFT:
            tags |= {t.lower() for t in raw.get('ContextTags') or []}
        elif kind == IT_FURNITURE:
            f = raw.split('/')
            tags |= {t.lower() for t in (f[11] if len(f) > 11 else '').split()}
        elif kind == IT_HAT:
            f = raw.split('/')
            tags |= {t.lower() for t in (f[4] if len(f) > 4 else '').split()}
        elif kind == IT_OBJECT:
            tags |= {t.lower() for t in raw.get('ContextTags') or []}
            if raw['GeodeDropsDefaultItems'] or raw.get('GeodeDrops'):
                tags.add('geode')
            if not raw['CanBeGivenAsGift']:
                tags.add('not_giftable')
        if r['name'] is not None:
            tags.add('item_' + sanitize_tag(r['name']))
        if r['type'] is not None:
            tags.add('item_type_' + sanitize_tag(r['type']))
        mach = self.data('Data/Machines').get(p + sid)
        if mach:
            tags.add('is_machine')
            rules = mach.get('OutputRules') or []
            if mach['HasOutput'] or rules:
                tags.add('machine_output')
            if mach['HasInput'] or any(t['Trigger'] & 1 for ru in rules for t in ru.get('Triggers') or []):
                tags.add('machine_input')
        if r['category'] == -4 and kind == IT_OBJECT and sid in self.data('Data/Fish'):
            f = self.data('Data/Fish')[sid].split('/')
            if f[1] == 'trap':
                tags.add(('fish_trap_location_' + f[4]).lower())
            else:
                tags.add(('fish_motion_' + f[2]).lower())
                d = int(f[1])
                tags.add('fish_difficulty_' + ('easy' if d <= 33 else 'medium' if d <= 66 else 'hard' if d <= 100
                                               else 'extremely_hard'))
                tags.add(('fish_favor_weather_' + f[7]).lower())
        if r['category'] in CATEGORY_TAG:
            tags.add(CATEGORY_TAG[r['category']])
        return tags

    @staticmethod
    def is_unique_tag(r, t):
        """per-item tags items.c derives at runtime: id_<qualified>, id_<descriptor>_<id>, item_<internal name>"""
        return t.startswith('id_') or (r['name'] is not None and t == 'item_' + sanitize_tag(r['name']))

    def tag_table(self):
        """Sorted lowercase tag strings; a tag's u16 id is its index. Holds every non-unique base tag (explicit
        data tags, item_type_*, category_*, fish_*, machine tags, geode/not_giftable), INSTANCE_TAGS, CODE_TAGS,
        and the per-item-unique tags that some Data/ file mentions as a whole token (e.g. FishPondData
        'item_lionfish'), so data lookups never need runtime derivation."""
        if '#tags' in self._cache:
            return self._cache['#tags']
        unique, common = set(), set(INSTANCE_TAGS) | set(CODE_TAGS)
        for k in self.ITEM_KINDS:
            for r in self.rows(k):
                for t in r['tags']:
                    (unique if self.is_unique_tag(r, t) else common).add(t)
        mentioned = set()
        for f in sorted(self.root.joinpath('Data').rglob('*.json')):
            for tok in re.findall(r"[!A-Za-z0-9_()'.-]+", f.read_text(encoding='utf-8')):
                mentioned.add(tok.lstrip('!').lower())
        table = sorted(common | (unique & mentioned))
        if len(table) >= 0xFFFF:
            raise ValueError('tag table overflow')
        self._cache['#tags'] = table
        return table


if __name__ == '__main__':
    import sys
    db = Db(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'staging')
    for q in sys.argv[2:]:
        print(q, db.resolve(q))


# ---- binary writing (shared by every v2 data .bin; C side: src/game/core/datafile.h) -----------------------------
# Common file frame: char[4] magic | u32 pool_off | u32 pool_len | body ... | pool. All little-endian, no
# padding, read byte-wise. A "str" field is a u32 offset into the pool (UTF-8, NUL-terminated); 0xFFFFFFFF = null.
NULL_STR = 0xFFFFFFFF
INT_NULL = -0x80000000     # i32 encoding of a null int? (GenericSpawnItemData.MaxItems)
import struct as _st


# ItemQueryResolver.DefaultResolvers (1.6.15): a spawn ItemId whose first word is one of these is a query
ITEM_QUERIES = ['ALL_ITEMS', 'DISH_OF_THE_DAY', 'FLAVORED_ITEM', 'ITEMS_LOST_ON_DEATH', 'ITEMS_SOLD_BY_PLAYER',
                'LOCATION_FISH', 'LOST_BOOK_OR_ITEM', 'LOST_UNIQUE_ITEMS', 'MONSTER_SLAYER_REWARDS',
                'MOVIE_CONCESSIONS_FOR_GUEST', 'RANDOM_ARTIFACT_FOR_DIG_SPOT', 'RANDOM_BASE_SEASON_ITEM',
                'RANDOM_ITEMS', 'SECRET_NOTE_OR_ITEM', 'SHOP_TOWN_KEY', 'TOOL_UPGRADES', 'PET_ADOPTION']


def is_item_query(qid):
    return qid is not None and qid.split(' ')[0].upper() in ITEM_QUERIES


class Bin:
    def __init__(self, magic):
        assert len(magic) == 4
        self.magic, self.b, self.pool, self.off = magic.encode(), bytearray(), bytearray(), {}

    def s(self, v):
        """intern a string, return its pool offset (NULL_STR for None)"""
        if v is None:
            return NULL_STR
        if v not in self.off:
            self.off[v] = len(self.pool)
            self.pool += v.encode('utf-8') + b'\0'
        return self.off[v]

    def u8(self, v): self.b += _st.pack('<B', v); return self
    def i8(self, v): self.b += _st.pack('<b', v); return self
    def u16(self, v): self.b += _st.pack('<H', v); return self
    def i16(self, v): self.b += _st.pack('<h', v); return self
    def u32(self, v): self.b += _st.pack('<I', v); return self
    def i32(self, v): self.b += _st.pack('<i', v); return self
    def f32(self, v): self.b += _st.pack('<f', v); return self
    def f64(self, v): self.b += _st.pack('<d', v); return self
    def str(self, v): return self.u32(self.s(v))
    def bool(self, v): return self.u8(1 if v else 0)
    def opt_i32(self, v): return self.i32(INT_NULL if v is None else v)
    def opt_bool(self, v): return self.u8(2 if v is None else 1 if v else 0)   # bool?: 0 false, 1 true, 2 null

    def strs(self, lst):
        """u16 count + str each (None list -> count 0xFFFF)"""
        if lst is None: return self.u16(0xFFFF)
        self.u16(len(lst))
        for x in lst: self.str(x)
        return self

    def strmap(self, d):
        """u16 count + (str key, str value) each, data order (None -> 0xFFFF)"""
        if d is None: return self.u16(0xFFFF)
        self.u16(len(d))
        for k, v in d.items(): self.str(k).str(None if v is None else str(v))
        return self

    def qmods(self, lst):
        """List<QuantityModifier>: u16 count (0xFFFF null) + {str Id, str Condition, u8 Modification, f32 Amount,
        u16 nRandom (0xFFFF null) + f32 each}"""
        if lst is None: return self.u16(0xFFFF)
        self.u16(len(lst))
        for q in lst:
            self.str(q['Id']).str(q['Condition']).u8(q['Modification']).f32(q['Amount'])
            ra = q.get('RandomAmount')
            self.u16(0xFFFF if ra is None else len(ra))
            for a in ra or []: self.f32(a)
        return self

    def item_ref(self, qid, db):
        """str id + u8 kind + u16 id: the resolved (kind, id) of a plain item id, kind 0 (IT_NONE) for item
        queries / kinds v2 has no table for. The string is kept as written, except that unqualified ids of
        kinds v2 has no table for are stored qualified (ItemRegistry.QualifyItemId)"""
        plain = qid and db and ' ' not in qid.strip() and not is_item_query(qid)
        r = db.resolve(qid) if plain else None
        if plain and not r and not qid.startswith('('):
            qid = db.qualify(qid) or qid   # "MoreWalls:3" -> "(WP)MoreWalls:3": the runtime can't qualify those
        return self.str(qid).u8(r[0] if r else 0).u16(r[1] if r else 0)

    def spawn(self, d, db):
        """GenericSpawnItemData(+WithCondition): item_ref ItemId, u16 nRandom (0 for null) + item_ref each,
        str Id, i32 MaxItems (INT_NULL = null), i32 MinStack, i32 MaxStack, i32 Quality, str ObjectInternalName,
        str ObjectDisplayName (static tokens resolved), str ObjectColor, i32 ToolUpgradeLevel, u8 IsRecipe,
        qmods StackModifiers, u8 StackModifierMode, qmods QualityModifiers, u8 QualityModifierMode,
        strmap ModData, str PerItemCondition, str Condition (null for the base class)"""
        dn = d.get('ObjectDisplayName')
        # item_query.c doesn't port ColoredObject.TrySetColor: no 1.6 data sets ObjectColor
        assert d.get('ObjectColor') is None, ('ObjectColor now used: port it in item_query.c', d.get('Id'))
        self.item_ref(d['ItemId'], db)
        ri = d.get('RandomItemId') or []
        self.u16(len(ri))
        for x in ri: self.item_ref(x, db)
        self.str(d['Id']).opt_i32(d.get('MaxItems'))
        self.i32(d['MinStack']).i32(d['MaxStack']).i32(d['Quality'])
        self.str(d.get('ObjectInternalName')).str(db.text(dn) if dn else dn).str(d.get('ObjectColor'))
        self.i32(d['ToolUpgradeLevel']).bool(d['IsRecipe'])
        self.qmods(d.get('StackModifiers')).u8(d['StackModifierMode'])
        self.qmods(d.get('QualityModifiers')).u8(d['QualityModifierMode'])
        self.strmap(d.get('ModData')).str(d.get('PerItemCondition')).str(d.get('Condition'))
        return self

    def bytes(self):
        body = bytes(self.b)
        pool_off = 12 + len(body)
        return self.magic + _st.pack('<II', pool_off, len(self.pool)) + body + bytes(self.pool)
