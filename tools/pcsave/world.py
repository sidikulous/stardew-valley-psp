"""What stands on the ground of every place: objects, machines, chests, trees, bushes, hoed soil, crops, furniture. The records
are those of src/game/world/wobj.h, chests.h, soil.c and furniture.h."""
import math, struct
from items import (BIGCRAFT, IDS, Item, NIL, OBJECT, T, TYPE, cactus, child, children, clamp, color, flag, make, number, object_id, pack,
                   point, points, real, text, turned, whole)

(ITEM, LITTER, SPOT, CRAFT, CHEST, FENCE, BARREL, DOLL) = range(1, 9)
(TREE, FRUITTREE, GRASS, FLOOR, DIRT) = range(32, 37)
(BUSH, CLUMP, GIANT) = range(64, 67)
SPAWNED, STUMP, FLIP, TAPPED, OPEN, READY, WATERED, USER = (1 << i for i in range(8))
FARM, FARMHOUSE, GREENHOUSE = T['places']['Farm'], T['places']['FarmHouse'], T['places']['Greenhouse']
WEST = T['places']['IslandWest']
WO_MAX, CHESTS, SLOTS, POTS, FURN_MAX, BOXES = 12000, 32767, 70, 2048, 2048, 255
JUNIMO_CHEST = 256
CHEST_IDS = {'130': 36, '232': 36, '216': 36, '165': 36, '275': 36, '248': 9, '256': 9, 'BigChest': 70, 'BigStoneChest': 70}
PAINTED = ('130', '232', 'BigChest', 'BigStoneChest')
CHEST_COLORS = [(0, 0, 0), (85, 85, 255), (119, 191, 255), (0, 170, 170), (0, 234, 175), (0, 170, 0), (159, 236, 0), (255, 234, 18), (255, 167, 18),
                (255, 105, 18), (255, 0, 0), (135, 0, 35), (255, 173, 199), (255, 117, 195), (172, 0, 198), (143, 0, 255), (89, 11, 142), (64, 64, 64),
                (100, 100, 100), (200, 200, 200), (254, 254, 254)]
FERT = {'368': 1, '369': 2, '919': 3, '370': 4, '371': 5, '920': 6, '465': 7, '466': 8, '918': 9}
FERT_SPEED = {7: 0.1, 8: 0.25, 9: 0.33}
SPRINKLERS = ('599', '621', '645')
EMPTY_TILE = bytes(7)


def s16(v): return clamp(int(v), -32768, 32767)


def tenth(v): return s16(round(v * 100))


def layer(kind): return 0 if kind < 32 else 1 if kind < 64 else 2


def cut(days, speed):
    """HoeDirt.applySpeedIncreases on the days of the growing phases"""
    days = list(days)
    off, rounds = math.ceil(struct.unpack('f', struct.pack('f', sum(days) * speed))[0]), 0
    while off > 0 and rounds < 3:
        for i, d in enumerate(days):
            if (i > 0 or d > 1) and d > 0:
                days[i] -= 1
                off -= 1
            if off <= 0: break
        rounds += 1
    return days


class World:
    def __init__(self, lost):
        self.lost = lost                  # lost(what, where): it could not come along
        self.rows, self.taken, self.chests = [], [set() for _ in range(3)], []
        self.pots, self.soil, self.signs, self.dolls = [], {}, [], []
        self.furniture, self.boxes, self.jukeboxes, self.pedestals = [], [], {}, {}

    # ---- items ----
    def item(self, e, where):
        try: return make(e, self.box)
        except ValueError as x:
            self.lost(str(x), where)
            return None

    def items(self, elements, where, most=SLOTS):
        out = [i for i in (self.item(e, where) for e in elements) if i]
        for i in out[most:]: self.lost('an item too many', where)
        return out[:most]

    def box(self, elements):
        """what lies in a dresser or a fish tank -> the number of its box"""
        got = [i for i in (self.item(e, 'furniture') for e in elements) if i]
        if not got: return 0
        if len(self.boxes) >= BOXES:
            self.lost('%d items in furniture' % len(got), 'the house')
            return 0
        self.boxes.append(got)
        return len(self.boxes)

    # ---- records ----
    def add(self, kind, loc, x, y, id, w=1, h=1, flags=0, stage=0, a=0, b=0, hp=0, minutes=0, held=None, name=''):
        if not (0 <= x and 0 <= y and x + w <= 256 and y + h <= 256):
            return self.lost(name or 'something outside the map', loc)
        cells = [loc << 16 | ty << 8 | tx for ty in range(y, y + h) for tx in range(x, x + w)]
        taken = self.taken[layer(kind)]
        if any(c in taken for c in cells) or len(self.rows) >= WO_MAX:
            return self.lost(name or 'something', loc)
        taken.update(cells)
        self.rows.append(struct.pack('<8BHhhhi', kind, loc, x, y, w, h, flags, stage & 255, id, s16(a), s16(b), s16(hp),
                                     clamp(minutes, -2147483648, 2147483647)) + pack(held))
        return True

    # ---- a whole place ----
    def place(self, e, loc, name):
        """e: a GameLocation"""
        for (x, y), o in spots(e, 'objects'): self.object(o, loc, x, y, name)
        for (x, y), f in spots(e, 'terrainFeatures'): self.feature(f, loc, x, y, name)
        for c in children(e, 'resourceClumps'): self.clump(c, loc)
        for b in children(e, 'largeTerrainFeatures'):
            if b.get(TYPE) == 'Bush' or b.find('datePlanted') is not None:
                x, y = point(b, 'tilePosition') if b.find('tilePosition') is not None else point(b, 'netTilePosition')
                self.bush(b, loc, int(x), int(y))
        for f in children(e, 'furniture'): self.seat(f, loc)
        track = text(e, 'miniJukeboxTrack')
        if track: self.jukeboxes[loc] = track

    def object(self, o, loc, x, y, where):
        typ, sid, name = o.get(TYPE) or 'Object', text(o, 'itemId'), text(o, 'name')
        at = (loc, x, y)
        if typ == 'Fence': return self.fence(o, at, sid)
        if typ == 'CrabPot' or (sid == '710' and not flag(o, 'bigCraftable')): return self.crabpot(o, at)
        if typ == 'Mannequin': return self.doll(o, at, sid)
        if typ == 'ItemPedestal':
            self.pedestals[(loc, x, y)] = self.item(child(o, 'heldObject'), where)
            return
        if typ == 'BreakableContainer' or name == 'Boulder' and at == (T['places']['Mine'], 27, 8): return                # the Dwarf's boulder: MINE has it
        if flag(o, 'bigCraftable') or typ in ('Chest', 'Cask', 'IndoorPot', 'Sign', 'MiniJukebox', 'Workbench', 'WoodChipper', 'Phone'):
            if typ == 'Chest' and sid not in CHEST_IDS: return self.gift(o, where)
            if sid not in IDS['BC']: return self.lost(name or sid, where)
            if sid in CHEST_IDS and (typ == 'Chest' or sid == '165'): return self.chest(o, at, sid, where)
            return self.machine(o, at, sid, where)
        if sid not in IDS['O']: return self.lost(name or sid, where)
        id, held = IDS['O'][sid], child(o, 'heldObject')
        if sid in ('590', 'SeedSpot'): return self.add(SPOT, *at, id)
        if T['category'].get(sid) == -999 or 'SupplyCrate' in name:
            return self.add(LITTER, *at, id, hp=max(number(o, 'minutesUntilReady'), 1), flags=FLIP if flag(o, 'flipped') else 0)
        if flag(o, 'isSpawnedObject'):
            farmed = number(o, 'SpecialVariable') == 724519                  # Object.specialVariable_farmedForageCrop
            return self.add(ITEM, *at, id, flags=SPAWNED, a=farmed, held=self.item(o, where), name=name)
        got = self.item(held, where)
        flags, b, minutes = 0, 0, 0
        if sid == '93': flags |= USER
        if sid in SPRINKLERS:
            if number(o, 'SpecialVariable') == 999999: flags |= OPEN          # a torch on it
            inside = child(held, 'heldObject') if held is not None else None
            if got and inside is not None:                                   # the enricher's fertilizer
                feed = children(inside, 'items')
                if feed: b, minutes = object_id(text(feed[0], 'itemId')), clamp(number(feed[0], 'stack', 1), 0, 999)
        self.add(ITEM, *at, id, flags=flags, b=b, minutes=minutes, held=got, name=name)

    def fence(self, o, at, sid):
        if sid not in IDS['O']: return self.lost(text(o, 'name'), at[0])
        gate = flag(o, 'isGate')
        hp, flags = round(real(o, 'health') * 50), (READY if gate else 0) | (OPEN if gate and number(o, 'gatePosition') == 88 else 0)
        if hp > 32767: hp, flags = hp // 2, flags | USER                      # a gate's health counts twice
        self.add(FENCE, *at, IDS['O'][sid], hp=hp, flags=flags, held=self.item(child(o, 'heldObject'), at[0]), name='fence')

    def crabpot(self, o, at):
        bait = child(o, 'bait')
        off = point(o, 'directionOffset')
        id = object_id(text(bait, 'itemId')) if bait is not None else 0
        fish = object_id(text(bait, 'preservedParentSheetIndex')) if bait is not None and text(bait, 'itemId') == 'SpecificBait' else 0
        self.add(ITEM, *at, IDS['O']['710'], a=off[0], b=off[1], hp=id - 65536 if id > 32767 else id, minutes=fish,
                 stage=clamp(number(o, 'tileIndexToShow', 710) - 709, 0, 8) if number(o, 'tileIndexToShow') else 0,
                 flags=READY if flag(o, 'readyForHarvest') else 0, held=self.item(child(o, 'heldObject'), at[0]), name='Crab Pot')

    def doll(self, o, at, sid):
        if sid not in IDS['M']: return self.lost(text(o, 'name') or 'mannequin', at[0])
        worn = [self.item(child(o, k), at[0]) for k in ('hat', 'shirt', 'pants', 'boots')]
        n = 0
        if any(worn) and len(self.dolls) < 255:
            self.dolls.append(worn)
            n = len(self.dolls)
        facing = text(o, 'facing')
        self.add(DOLL, *at, IDS['M'][sid], a=n, stage=whole(facing, 2) & 3, flags=USER if flag(o, 'swappedWithFarmerTonight') else 0)

    def chest(self, o, at, sid, where):
        if sid == '165':                                                     # Auto-Grabber: an Object that holds a Chest
            inside, shown = child(o, 'heldObject'), flag(o, 'showNextIndex')
            stuff = children(inside, 'items') if inside is not None else []
        else:
            if not flag(o, 'playerChest', True) or child(o, 'giftbox') is not None and flag(o, 'giftbox'): return self.gift(o, where)
            stuff, shown = children(o, 'items'), False
        b = 0
        if sid in PAINTED:
            c = color(o, 'playerChoiceColor')
            if c in CHEST_COLORS: b = CHEST_COLORS.index(c)
            elif c: b = min(range(1, 21), key=lambda i: sum((p - q) ** 2 for p, q in zip(c, CHEST_COLORS[i])))
        shared = IDS['BC'][sid] == JUNIMO_CHEST
        if self.add(CHEST, *at, IDS['BC'][sid], a=-1 if shared else len(self.chests), b=b, flags=READY if shown else 0, name=text(o, 'name')) and not shared:
            self.chests.append(self.items(stuff, where, CHEST_IDS[sid]))

    def gift(self, o, where):
        """a chest that is not the farmer's own (a present, treasure): the port sets those up itself"""
        if number(o, 'giftboxIndex') or flag(o, 'giftbox') or not flag(o, 'playerChest', True) or where == 'Cabin': return
        for i in self.items(children(o, 'items'), where): self.lost(text(o, 'name') or 'chest', where)

    def machine(self, o, at, sid, where):
        typ, id, held = o.get(TYPE), IDS['BC'][sid], child(o, 'heldObject')
        rules, minutes = T['machines'].get(sid, []), number(o, 'minutesUntilReady')
        flags = (READY if flag(o, 'readyForHarvest') else 0) | (OPEN if flag(o, 'showNextIndex') else 0) | (FLIP if flag(o, 'flipped') else 0)
        a = b = hp = stage = 0
        got = None
        if typ == 'Sign' or sid in ('37', '38', '39'): got = self.item(child(o, 'displayItem'), where)
        elif sid == 'TextSign':
            t = text(o, 'signText')
            if t:
                self.signs.append(t)
                a = len(self.signs)
        elif typ == 'IndoorPot':
            if len(self.pots) >= POTS: return self.lost('Garden Pot', where)
            dirt, bush = child(o, 'hoeDirt'), child(o, 'bush')
            self.pots.append(self.tile(dirt, where) or b'\1' + bytes(6))
            a = len(self.pots)
            if bush is not None: self.bush(bush, *at, pot=True)
        elif held is not None and held.get(TYPE) != 'Chest': got = self.item(held, where)
        if typ == 'Cask': hp = clamp(round(real(o, 'daysToMature') * 500), 0, 32767)
        elif got and typ != 'Sign' and sid not in ('37', '38', '39', 'TextSign'):
            rule, last = text(o, 'lastOutputRuleId'), child(o, 'lastInputItem')
            if rule in rules: a = rules.index(rule) + 1
            if last is not None:
                it = self.item(last, where)
                if it:
                    b = it.id - 65536 if it.id > 32767 else it.id
                    hp = it.kind << 8 | it.quality
        if 'arecrow' in text(o, 'name'): a = clamp(number(o, 'SpecialVariable'), 0, 32767)                   # the crows it has scared
        if typ == 'Torch' and flag(o, 'isOn', True): flags |= USER
        base = number(o, 'parentSheetIndex')
        if sid.isdigit() and 0 < base - int(sid) < 32: stage = base - int(sid)
        if not got and not minutes and sid in T['machines']: minutes = -1
        self.add(CRAFT, *at, id, flags=flags, stage=stage, a=a, b=b, hp=hp, minutes=minutes, held=got, name=text(o, 'name'))

    # ---- soil ----
    def tile(self, d, where):
        """a HoeDirt -> the 7 bytes of a tile (hoedirt.h, crop.h)"""
        if d is None: return None
        f = FERT.get(text(d, 'fertilizer').removeprefix('(O)'), 0)
        dirt = 2 if number(d, 'state') == 1 else 1
        c = child(d, 'crop')
        if c is None or flag(c, 'forageCrop'): return struct.pack('<BBHBBB', dirt, f, 0, 0, 0, 0)
        seed = text(c, 'seedIndex')
        crop = T['crops'].get(seed)
        if not crop:
            harvest, row = text(c, 'indexOfHarvest'), number(c, 'rowInSpriteSheet', -1)
            seed = next((k for k, v in T['crops'].items() if v['harvest'] == harvest and v['row'] == row), '')
            crop = T['crops'].get(seed)
        if not crop or seed not in IDS['O']:
            self.lost('a crop (%s)' % (text(c, 'seedIndex') or text(c, 'indexOfHarvest')), where)
            return struct.pack('<BBHBBB', dirt, f, 0, 0, 0, 0)
        days = [whole(x.text) for x in children(c, 'phaseDays')]
        days = [n for n in days if n < 9999]
        n, flags = len(crop['days']), 0
        for paddy, agri in ((0, 0), (0, 1), (1, 0), (1, 1)):
            if paddy and not crop.get('paddy'): continue
            speed = FERT_SPEED.get(f, 0) + 0.25 * paddy + 0.1 * agri
            if (cut(crop['days'], speed) if speed else crop['days']) == days:
                flags = agri << 2 | paddy << 3
                break
        look = 0
        if crop['row'] == 23: look = clamp(number(c, 'phaseToShow'), 0, 6)
        elif crop['tints']:
            t = color(c, 'tintColor')
            if t: look = 1 + min(range(len(crop['tints'])), key=lambda i: sum((p - q) ** 2 for p, q in zip(t, crop['tints'][i])))
        flags |= flag(c, 'fullGrown') | flag(c, 'dead') << 1 | (look & 7) << 4 | flag(c, 'flip') << 7
        phase = clamp(number(c, 'currentPhase'), 0, n)
        return struct.pack('<BBHBBB', dirt, f, IDS['O'][seed], phase, clamp(number(c, 'dayOfCurrentPhase'), 0, 255), flags)

    def feature(self, f, loc, x, y, where):
        typ = f.get(TYPE)
        if typ == 'HoeDirt': self.dirt(f, loc, x, y, where)
        elif typ == 'Tree': self.tree(f, loc, x, y)
        elif typ == 'FruitTree': self.fruit_tree(f, loc, x, y, where)
        elif typ in ('Grass', 'CosmeticPlant'):
            if typ == 'Grass' and number(f, 'numberOfWeeds') > 0:
                self.add(GRASS, loc, x, y, clamp(number(f, 'grassType', 1), 1, 7), hp=clamp(number(f, 'numberOfWeeds'), 1, 4), minutes=blades(x, y), stage=x * 7 + y * 13 & 255 & weeds(x, y))
        elif typ == 'Flooring':
            which = text(f, 'whichFloor')
            if which.isdigit() and int(which) <= 12:
                self.add(FLOOR, loc, x, y, int(which), stage=clamp(number(f, 'whichView'), 0, 15))
            else: self.lost('a floor (%s)' % which, where)
        elif typ == 'Bush' or f.find('datePlanted') is not None: self.bush(f, loc, x, y)
        elif typ: self.lost(typ, where)

    def dirt(self, f, loc, x, y, where):
        size = {FARM: (256, 256), GREENHOUSE: (20, 24), WEST: (110, 110)}.get(loc)
        c = child(f, 'crop')
        wild = text(c, 'whichForageCrop') if c is not None and flag(c, 'forageCrop') else ''
        if wild: return self.add(DIRT, loc, x, y, IDS['O']['829' if wild == '2' else '399'], flags=WATERED if number(f, 'state') == 1 else 0)
        if size and 0 <= x < size[0] and 0 <= y < size[1]:
            self.soil.setdefault(loc, {})[(x, y)] = self.tile(f, where)
        else:
            if c is not None: self.lost('a crop', where)
            self.add(DIRT, loc, x, y, 0, flags=WATERED if number(f, 'state') == 1 else 0)

    # ---- plants ----
    def tree(self, f, loc, x, y):
        kind = text(f, 'treeType') or '1'
        if not kind.isdigit() or kind not in T['wild_trees']: return self.lost('a tree (%s)' % kind, loc)
        flags = (STUMP if flag(f, 'stump') else 0) | (FLIP if flag(f, 'flipped') else 0) | (TAPPED if flag(f, 'tapped') else 0) | (READY if flag(f, 'hasSeed') else 0)
        a = (flag(f, 'fertilized') | flag(f, 'hasMoss') << 1 | flag(f, 'wasShakenToday') << 2 | flag(f, 'isTemporaryGreenRainTree') << 3 | flag(f, 'stopGrowingMoss') << 4)
        self.add(TREE, loc, x, y, int(kind), flags=flags, stage=clamp(number(f, 'growthStage'), 0, 15), hp=tenth(real(f, 'health', 10)), a=a, name='a tree')

    def fruit_tree(self, f, loc, x, y, where):
        sid = text(f, 'treeId')
        if sid not in T['fruit_trees']: return self.lost('a fruit tree (%s)' % sid, where)
        fruit = child(f, 'fruit')
        n = 0 if fruit is None else len(f.findall('fruit')) if fruit.find('itemId') is not None else len(fruit)
        minutes = clamp(number(f, 'struckByLightningCountdown'), 0, 255) | clamp(number(f, 'growthRate', 1) - 1, 0, 3) << 8 | flag(f, 'greenHouseTileTree') << 16
        flags = (STUMP if flag(f, 'stump') else 0) | (FLIP if flag(f, 'flipped') else 0)
        self.add(FRUITTREE, loc, x, y, IDS['O'][sid], a=clamp(number(f, 'daysUntilMature'), -30000, 32767), stage=clamp(number(f, 'growthStage'), 0, 4), b=clamp(n, 0, 3),
                 hp=tenth(real(f, 'health', 10)), minutes=minutes, flags=flags, name='a fruit tree')

    def bush(self, b, loc, x, y, pot=False):
        size = clamp(number(b, 'size'), 0, 4)
        self.add(BUSH, loc, x, y, size, w=(1, 2, 3, 1, 2)[size], a=number(b, 'tileSheetOffset'), minutes=number(b, 'datePlanted'), hp=tenth(real(b, 'health')),
                 flags=(FLIP if flag(b, 'flipped') else 0) | (USER if pot else 0), name='a bush')

    def clump(self, c, loc):
        x, y = point(c, 'tile') if c.find('tile') is not None else point(c, 'netTile')
        w, h, hp = clamp(number(c, 'width', 2), 1, 8), clamp(number(c, 'height', 2), 1, 8), real(c, 'health')
        if c.get(TYPE) == 'GiantCrop':
            grown = T['giant'].get(text(c, 'id'))
            sid = (grown[0] if grown else text(c, 'parentSheetIndex')).removeprefix('(O)')
            if sid not in IDS['O']: return self.lost('a giant crop', loc)
            return self.add(GIANT, loc, int(x), int(y), IDS['O'][sid], w=w, h=h, hp=hp)
        self.add(CLUMP, loc, int(x), int(y), number(c, 'parentSheetIndex'), w=w, h=h, hp=tenth(hp), name='a stump or boulder')

    # ---- furniture ----
    def seat(self, f, loc):
        sid, typ = text(f, 'itemId'), f.get(TYPE) or 'Furniture'
        x, y = point(f, 'tileLocation')
        x, y = int(x), int(y)
        if sid not in IDS['F']: return self.lost(text(f, 'name') or sid, loc)
        if not (0 <= x < 256 and 0 <= y < 256) or len(self.furniture) >= FURN_MAX: return self.lost(text(f, 'name') or 'furniture', loc)
        inside = children(f, 'heldItems')
        if len(inside) == 1 and inside[0].get(TYPE) is None and inside[0].find('itemId') is None: inside = list(inside[0])
        seed = cactus(f) if typ == 'RandomizedPlantFurniture' else number(f, 'generationSeed')
        flags = 1 if flag(f, 'isOn') else 0
        self.furniture.append(struct.pack('<5BH', loc, x, y, turned(f), flags, IDS['F'][sid]) + pack(self.item(child(f, 'heldObject'), loc)) +
                              struct.pack('<Bi', self.box(inside) if inside else 0, clamp(seed, -2147483648, 2147483647)))

    # ---- chunks ----
    def objects_chunk(self):
        out = [struct.pack('<H', len(self.rows)), *self.rows, struct.pack('<H', len(self.chests))]
        for c in self.chests: out += [b'\1', *(pack(i) for i in c), bytes(SLOTS - len(c))]
        return b''.join(out)

    def soil_chunk(self):
        out = []
        for loc, w in ((GREENHOUSE, 20), (WEST, 110)):
            tiles = sorted((y * w + x, t) for (x, y), t in self.soil.get(loc, {}).items())
            out += [struct.pack('<H', len(tiles)), *(struct.pack('<H', i) + t for i, t in tiles)]
        out += [struct.pack('<H', len(self.pots)), *(struct.pack('<H', i) + t for i, t in enumerate(self.pots))]
        return b''.join(out)

    def furniture_chunk(self):
        out = [b'\1', struct.pack('<H', len(self.furniture)), *self.furniture, bytes([BOXES])]
        for i in range(BOXES):
            box = self.boxes[i] if i < len(self.boxes) else []
            out += [struct.pack('<H', len(box)), *(pack(k) for k in box)]
        return b''.join(out)


def blades(x, y):
    """Grass.setUpRandom is not saved either: any look will do, the same for the same tile"""
    r, out = x * 7919 + y * 104729, 0
    for i in range(4):
        out |= (r % 5 | r // 5 % 5 << 3 | r // 25 % 2 << 6) << 7 * i
        r = r * 1103515245 + 12345 & 0x7FFFFFFF
    return out


def weeds(x, y):
    r, out = x * 31 + y * 17, 0
    for i in range(4):
        out |= r % 3 << 2 * i
        r = r * 1103515245 + 12345 >> 3 & 0xFFFFFF
    return out


def spots(e, name):
    """the (x, y), value pairs of an objects or terrainFeatures dictionary"""
    return (((x, y), v) for x, y, v in points(e, name) if v.get(NIL) != 'true')
