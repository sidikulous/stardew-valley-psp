"""The buildings of the farm and who lives in them: animals, pets, horses, slimes, the farmer's children. The records are those
of src/game/buildings/building.c, paint.c, src/game/fishing/fishpond.c and src/game/animals/*.c."""
import struct
from items import (HAT, IDS, T, TYPE, child, children, clamp, color, flag, number, object_id, pack, pairs, point, real, text, whole)

LOC, SLOTS = T['loc'], T['loc']['BUILDING_MAX']
FARM, FARMHOUSE = T['places']['Farm'], T['places']['FarmHouse']
MAX_ANIMALS, MAX_PETS, MAX_KIDS, MAX_SLIMES, BOXES = 512, 24, 4, 640, SLOTS * 2 - 1
PRODUCE = ('chickeneggslayed', 'duckeggslayed', 'rabbitwoolproduced', 'cowmilkproduced', 'goatmilkproduced', 'sheepwoolproduced', 'trufflesfound')
SLIMES = ('Green Slime', 'Frost Jelly', 'Sludge', 'Tiger Slime', 'Prismatic Slime')


def s8(v): return clamp(int(v), -128, 127)
def u8(v): return clamp(int(v), 0, 255)
def s16(v): return clamp(int(v), -32768, 32767)
def s32(v): return clamp(int(v), -2147483648, 2147483647)


def fixed(s, n):
    """a text in n bytes, cut between two letters"""
    b = (s or '').encode()[:n - 1].decode('utf-8', 'ignore').encode()
    return b + bytes(n - len(b))


def short(s, most):
    """a length byte and at most most - 1 bytes of text"""
    b = (s or '').encode()[:most - 1].decode('utf-8', 'ignore').encode()
    return bytes([len(b)]) + b


def interior(slot): return LOC['BUILDING0'] + slot if slot < LOC['BUILDING_LOW'] else LOC['BUILDING1'] + slot - LOC['BUILDING_LOW']


def days(e, name):
    """a WorldDate -> the port's days_played(): 1 on the first day, -1 for none"""
    d = child(e, name)
    if d is not None and len(d) == 1: d = d[0]
    if d is None or not len(d): return -1
    season = ('spring', 'summer', 'fall', 'winter')
    s = text(d, 'Season').lower()
    return (number(d, 'Year', 1) - 1) * 112 + (season.index(s) if s in season else 0) * 28 + number(d, 'DayOfMonth', 1)


def hat_of(e, world, where):
    h = child(e, 'hat')
    it = world.item(h, where) if h is not None else None
    return struct.pack('<BH', HAT, it.id) if it and it.kind == HAT else bytes(3)


class Farm:
    def __init__(self, world, lost, others):
        """others: the co-op players by their number"""
        self.world, self.lost, self.others = world, lost, others
        self.rows, self.boxes, self.ponds, self.paint, self.stables, self.bowls = [], [], [], [], {}, {}
        self.huts, self.homes, self.home_types, self.hay = [(0, 0)] * SLOTS, {}, {}, 0
        self.animals, self.pets, self.horses, self.kids, self.slimes = [], [], [], [], []
        self.hutch = [(0, 0, 0)] * SLOTS
        self.inside = {}                       # the name of an interior -> its place
        self.count, self.kid_names = 0, set()

    # ---- buildings ----
    def buildings(self, farm):
        self.hay = clamp(number(farm, 'piecesOfHay'), 0, 65535)
        first = {'Farmhouse', 'Shipping Bin'}
        for b in children(farm, 'buildings'):
            kind = text(b, 'buildingType')
            known = T['buildings'].get(kind)
            x, y = number(b, 'tileX'), number(b, 'tileY')
            if not known or not (0 <= x < 256 and 0 <= y < 256) or self.count >= SLOTS:
                self.lost('a building (%s)' % kind, 'the farm')
                continue
            slot = self.count
            self.count += 1
            self.building(b, kind, known, slot, x, y, kind in first)
            first.discard(kind)

    def building(self, b, kind, known, slot, x, y, external):
        up = text(b, 'upgradeName')
        up_days = number(b, 'daysUntilUpgrade')
        if up not in T['buildings'] or up_days <= 0: up = ''
        skin = text(b, 'skinId')
        if skin not in known['skins']: skin = ''
        flags = flag(b, 'animalDoorOpen') | flag(b, 'magical') << 1 | external << 2 | flag(b, 'watered') << 3
        chests = [-1, -1]
        stock = {text(c, 'name'): c for c in children(b, 'buildingChests')}
        for i, name in enumerate(known['chests'][:2]):
            if name in stock and len(self.boxes) < BOXES:
                self.boxes.append(self.world.items(children(stock[name], 'items'), kind, 36))
                chests[i] = len(self.boxes) - 1
        indoors = child(b, 'indoors')
        self.rows.append(bytes([slot]) + short(kind, 32) + short(up, 32) + short(skin, 32) +
                         struct.pack('<BBbbBBhh', x, y, s8(number(b, 'daysOfConstructionLeft')), s8(max(up_days, 0)), flags, u8(number(b, 'currentOccupants')), *chests))
        p = child(b, 'buildingPaintColor')
        if p is not None:
            parts = [(not flag(p, 'Color%dDefault' % i, True), number(p, 'Color%dHue' % i), number(p, 'Color%dSaturation' % i), number(p, 'Color%dLightness' % i)) for i in (1, 2, 3)]
            if any(q[0] for q in parts):
                self.paint.append(bytes([slot]) + b''.join(struct.pack('<BHBb', on, clamp(h, 0, 360), clamp(s, 0, 75), s8(l)) for on, h, s, l in parts))
        if kind == 'Fish Pond': self.pond(b, slot)
        elif kind == 'Junimo Hut': self.huts[slot] = (flag(b, 'noHarvest') | flag(b, 'shouldSendOutJunimos') << 1, max(number(b, 'raisinDays'), 0))
        elif kind == 'Stable': self.stables[text(b, 'HorseId') or text(b, 'id')] = (slot, x, y)
        elif kind == 'Pet Bowl': self.bowls[text(b, 'petGuid')] = slot
        if indoors is None: return
        loc = interior(slot)
        if kind == 'Cabin':                                                      # the port's cabins are small ones, and nobody moves in
            who = self.others.get(text(indoors, 'farmhandReference'))
            if who is not None and number(who, 'houseUpgradeLevel') > 0: return self.lost('the rooms of the cabin of ' + (text(who, 'name') or 'another player'), 'the farm')
            for it in self.world.items(children(child(indoors, 'fridge'), 'items'), kind): self.lost('something in the fridge', 'a cabin')
        for n in ('uniqueName', 'name'):
            if text(indoors, n): self.inside.setdefault(text(indoors, n), loc)
        self.world.place(indoors, loc, kind)
        for i in children(indoors, 'animalsThatLiveHere'): self.homes[(i.text or '').strip()] = slot
        self.home_types.setdefault(known.get('inside') or kind, slot)
        self.herd(indoors, loc, slot)
        if indoors.get(TYPE) == 'SlimeHutch':
            wet = sum((w.text == 'true') << i for i, w in enumerate(children(indoors, 'waterSpots')[:4]))
            self.hutch[slot] = (wet, s8(number(indoors, 'slimeMatingsLeft')), 0)
            for c in children(indoors, 'characters'): self.slime(c, loc)

    def pond(self, b, slot):
        c = color(b, 'overrideWaterColor')
        tinted = bool(c) and c != (255, 255, 255)
        f = flag(b, 'hasCompletedRequest') | flag(b, 'goldenAnimalCracker') << 1 | flag(b, 'hasSpawnedFish') << 2 | tinted << 3
        fish = object_id(text(b, 'fishType'))
        w = self.world
        self.ponds.append(struct.pack('<BHBBBBIBHhBBB', slot, fish, clamp(number(b, 'currentOccupants'), 0, 10) if fish else 0, clamp(number(b, 'maxOccupants'), 0, 10),
                                      u8(number(b, 'lastUnlockedPopulationGate')), number(b, 'nettingStyle') & 3, clamp(number(b, 'daysSinceSpawn'), 0, 0xFFFFFFFF), f,
                                      number(b, 'seedOffset') & 0xFFFF, s16(number(b, 'neededItemCount', -1)), *(c if tinted else (255, 255, 255))) +
                          b''.join(pack(w.item(child(b, k), 'a fish pond')) for k in ('sign', 'output', 'neededItem')))

    # ---- animals ----
    def herd(self, place, loc, slot):
        for k, a in pairs(place, 'animals'): self.animal(a, loc, slot)

    def animal(self, a, loc, slot):
        kind, me = text(a, 'type'), number(a, 'myID')
        known = T['animals'].get(kind)
        home = self.homes.get(str(me), slot)
        if home is None or home < 0: home = self.home_types.get(text(a, 'buildingTypeILiveIn'), -1)
        if not known or home < 0 or len(self.animals) >= MAX_ANIMALS:
            return self.lost('%s (%s)' % (text(a, 'name') or 'an animal', kind), 'the farm')
        skin = text(a, 'skinID')
        parent = number(a, 'parentId', -1)
        x, y = point(a, 'Position')
        f = flag(a, 'wasPet') | flag(a, 'wasAutoPet') << 1 | flag(a, 'allowReproduction', True) << 2 | flag(a, 'hasEatenAnimalCracker') << 3
        self.animals.append(struct.pack('<bIibBhhhBBHBhBBhhB', known['skins'].index(skin) if skin in known['skins'] else -1, me & 0xFFFFFFFF,
                                        -1 if parent <= 0 else s32((parent & 0xFFFFFFFF) - (1 << 32) if parent & 1 << 31 else parent & 0xFFFFFFFF), home, loc,
                                        s16(number(a, 'age')), s16(number(a, 'daysOwned', -1)), s16(number(a, 'friendshipTowardFarmer')), u8(number(a, 'happiness')),
                                        u8(number(a, 'fullness')), object_id(text(a, 'currentProduce')), clamp(number(a, 'produceQuality'), 0, 4), s16(number(a, 'daysSinceLastLay')),
                                        clamp(number(a, 'moodMessage'), 0, 6), f, s16(x), s16(y), number(a, 'FacingDirection', 2) & 3) + short(kind, 32) + short(text(a, 'name') or text(a, 'displayName'), 48))

    def slime(self, c, loc):
        name = text(c, 'name')
        if c.get(TYPE) not in ('GreenSlime', 'BigSlime') or len(self.slimes) >= MAX_SLIMES: return
        if c.get(TYPE) == 'BigSlime': return self.lost('a big slime', 'the slime hutch')
        self.slimes.append((c, loc, SLIMES.index(name) if name in SLIMES else 0))

    # ---- people and pets in the house and on the farm ----
    def characters(self, place, loc, player):
        for c in children(place, 'characters'):
            typ = c.get(TYPE)
            if typ == 'Child': self.child(c)
            elif typ in ('Pet', 'Cat', 'Dog'): self.pet(c, loc, player)
            elif typ == 'Horse': self.horse(c, loc)

    def child(self, c):
        self.kid_names.add(text(c, 'name'))
        if len(self.kids) >= MAX_KIDS: return self.lost(text(c, 'name'), 'the house')
        x, y = point(c, 'Position')
        male = (text(c, 'Gender') or text(c, 'gender')) not in ('Female', '1')
        self.kids.append(short(text(c, 'name'), 48) + struct.pack('<BBhb', male, flag(c, 'darkSkinned'), clamp(number(c, 'daysOld'), 0, 32767), clamp(number(c, 'age'), 0, 3)) +
                         hat_of(c, self.world, 'the house') + struct.pack('<iib', s32(x), s32(y), number(c, 'FacingDirection', 2) & 3))

    def pet(self, c, loc, player):
        kind = text(c, 'petType') or c.get(TYPE)
        breed = text(c, 'whichBreed') or '0'
        if kind not in T['pets'] or len(self.pets) >= MAX_PETS: return self.lost('%s (%s)' % (text(c, 'name'), kind), 'the farm')
        if breed not in T['pets'][kind]: breed = '0'
        guid = text(c, 'petId') or text(c, 'guid')
        last = max([number_of(v) for k, v in pairs(c, 'lastPetDay') if str(k) == player] or [-1]) + 1 or -1             # days_played()
        x, y = point(c, 'Position')
        loc = loc if loc in (FARM, FARMHOUSE) else FARMHOUSE
        self.pets.append(struct.pack('<i', len(self.pets) + 1) + fixed(kind, 12) + fixed(breed, 8) + fixed(text(c, 'displayName') or text(c, 'name'), 24) +
                         struct.pack('<bBbiiiihBBBB', s8(self.bowls.get(guid, -1)), loc, number(c, 'FacingDirection', 2) & 3, s32(x), s32(y), s32(last), s32(number(c, 'timesPet')),
                                     clamp(number(c, 'friendshipTowardFarmer'), 0, 1000), flag(c, 'grantedFriendshipForPet'), flag(c, 'isSleepingOnFarmerBed'), 0, 0) +
                         hat_of(c, self.world, 'the farm'))

    def horse(self, c, loc):
        home = self.stables.get(text(c, 'HorseId'))
        if not home: return
        x, y = point(c, 'Position')
        name = text(c, 'name')
        self.horses.append((home[0], struct.pack('<BBBBBii', home[0], 1, loc, number(c, 'FacingDirection', 2) & 3, flag(c, 'ateCarrotToday'), s32(x), s32(y)) +
                            fixed(name, 24) + hat_of(c, self.world, 'the stable'), name))

    # ---- chunks ----
    def buildings_chunk(self, built, moved):
        names = [n for n in T['buildings'] if n in built][:32]                    # in the port's own order
        out = [struct.pack('<BH', len(self.rows), self.hay), *self.rows, bytes([len(names)]), *(short(n, 32) for n in names), bytes([len(self.boxes)])]
        for i, box in enumerate(self.boxes): out += [bytes([i]), *(pack(k) for k in box), bytes(36 - len(box))]
        return b''.join(out) + bytes([moved])

    def ponds_chunk(self): return bytes([len(self.ponds)]) + b''.join(self.ponds)
    def huts_chunk(self): return bytes([SLOTS]) + b''.join(struct.pack('<BI', f, r) for f, r in self.huts)
    def paint_chunk(self): return bytes([len(self.paint)]) + b''.join(self.paint)

    def animals_chunk(self, stats):
        cows = b''.join(struct.pack('<hhB', (98 + 3 * i) * 64, 20 * 64, 2) for i in range(2))
        return struct.pack('<H7I', len(self.animals), *(clamp(stats.get(k, 0), 0, 0xFFFFFFFF) for k in PRODUCE)) + b''.join(self.animals) + cows

    def pets_chunk(self): return bytes([len(self.pets)]) + b''.join(self.pets)

    def horses_chunk(self, name):
        self.horses.sort(key=lambda h: h[0])
        rows = {h[0]: h[1] for h in self.horses}
        return bytes([bool(name)]) + fixed(name, 24) + bytes([len(rows)]) + b''.join(rows.values())

    def kids_chunk(self, tossed): return bytes([len(self.kids)]) + struct.pack('<i', s32(tossed)) + b''.join(self.kids)

    def slimes_chunk(self):
        out = [struct.pack('<H', len(self.slimes))]
        for c, loc, name in self.slimes:
            col = color(c, 'color') or (0, 255, 0)
            x, y = point(c, 'Position')
            drops = [object_id(d.text) for d in children(c, 'objectsToDrop')]
            drops = [d if d < 32768 else d - 65536 for d in drops if d][:8]
            cute = flag(c, 'cute', True)
            out.append(struct.pack('<8B5h4B4i2i', loc, cute | flag(c, 'leftDrift') << 1 | flag(c, 'hasSpecialItem') << 2 | flag(c, 'prismatic') << 3 | (not flag(c, 'firstGeneration')) << 7, name, 0, u8(number(c, 'specialNumber')),
                                   u8(number(c, 'slipperiness', 2)), u8(number(c, 'Speed', 2)), len(drops), s16(number(c, 'health')), s16(number(c, 'maxHealth')), s16(number(c, 'damageToFarmer')),
                                   s16(number(c, 'resilience')), s16(number(c, 'experienceGained')), *col, 255, s32(x), s32(y), s32(real(child(c, 'scale'), 'float', 1) * 10000 if child(c, 'scale') is not None else 10000),
                                   s32(real(c, 'missChance') * 10000), s32(number(c, 'readyToMate', 0)), s32(number(c, 'ageUntilFullGrown'))) + b''.join(struct.pack('<h', d) for d in drops))
        return b''.join(out) + b''.join(struct.pack('<BbB', *h) for h in self.hutch)


def number_of(e): return whole(e.text, -1)
