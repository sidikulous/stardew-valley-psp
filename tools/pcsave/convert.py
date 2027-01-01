#!/usr/bin/env python3
"""convert.py: a farm of Stardew Valley 1.6 for the PC -> a farm file that the PSP game takes in as a new farm.
    python3 tools/pcsave/convert.py [--json] SAVE [FOLDER | OUT.farm]
SAVE: the folder of a saved farm, or its file. Without the second one it is only read and described. --json is for the converter app.
The parts are in the order and the layout of the game's own save (src/game/core/save.c, modules.c); tables.json has the numbers."""
import json, re, struct, sys, zlib
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from items import (BOOTS, HAT, IDS, KIND, NIL, OBJECT, PANTS, SHIRT, T, TOOL, TRINKET, TYPE, Item, child, children, clamp, color, flag, number,
                   object_id, pack, pairs, point, points, real, text, whole)
from world import World
from farm import Farm, days, fixed, number_of, s16, s32, s8, short, u8
from people import Flags, bundles, cs_hash, friends, notes, orders, quests, statistics, topics

WEATHER = ('Sun', 'Rain', 'Storm', 'Wind', 'Snow', 'GreenRain', 'Festival', 'Wedding')
SEASONS = ('spring', 'summer', 'fall', 'winter')
FARMS = {f['id']: i for i, f in enumerate(T['farms'])} | {f['key']: i for i, f in enumerate(T['farms'])}
PLACES = T['places']
FARM, FARMHOUSE, ISLANDHOUSE = PLACES['Farm'], PLACES['FarmHouse'], PLACES['IslandFarmHouse']
NUTS = ('IslandFishing', 'VolcanoNormalChest', 'VolcanoRareChest', 'VolcanoBarrel', 'VolcanoMining', 'VolcanoMonsterDrop', 'MusselStone', 'IslandFarming',
        'TigerSlimeNut', 'Darts', 'Birdie', 'Island_N_BuriedTreasureNut', 'Island_W_BuriedTreasureNut', 'Island_W_BuriedTreasureNut2')
WHITE = 0xFFFFFFFF


class NotASave(ValueError):
    """args[0]: a key of WHY; args[1]: what to put into the sentence"""
    def __str__(self): return WHY[self.args[0]].format(self.args[1])


WHY = {'NOT_FOUND': 'There is no saved farm in {}. Select the folder of one farm. Its name is the name of the farmer and a number, for example Ann_123456789.',
       'NOT_A_SAVE': '{} is not a saved farm of Stardew Valley.',
       'BROKEN': '{} is damaged or not complete. If this farm still opens on the PC, sleep one night there and try again.',
       'TOO_OLD': 'This farm was saved by version {}. Open it in Stardew Valley 1.6 on the PC, sleep one night, and try again.',
       'TOO_NEW': 'This farm was saved by version {}. The PSP game has version 1.6.15 and cannot read newer farms.',
       'MODDED_FARM': 'The map of this farm ({}) comes from a mod. The PSP game has only the maps of the original.'}


# ---- reading ----
def find(path):
    """the save file for a folder or a file the user picked"""
    p = Path(path)
    if p.is_dir():
        files = [f for f in p.iterdir() if f.is_file() and not f.name.startswith(('SaveGameInfo', '.')) and not f.name.endswith(('_old', '.bak', '.farm'))]
        same = [f for f in files if f.name == p.name]
        good = same or [f for f in sorted(files, key=lambda f: -f.stat().st_size) if f.stat().st_size > 50000 and f.name.rsplit('_', 1)[-1].isdigit()]
        if not good: raise NotASave('NOT_FOUND', p.name)
        return good[0]
    if not p.is_file(): raise NotASave('NOT_FOUND', p.name)
    if p.name.startswith('SaveGameInfo'): return find(p.parent)
    return p


def load(path):
    p = find(path)
    raw = p.read_bytes()
    if raw[:1] == b'\x78' and raw[1:2] in (b'\x01', b'\x9c', b'\xda', b'\x5e'):
        try: raw = zlib.decompress(raw)
        except zlib.error: raise NotASave('BROKEN', p.name) from None
    if not raw.lstrip(b'\xef\xbb\xbf \r\n\t').startswith(b'<'): raise NotASave('NOT_A_SAVE', p.name)
    try: root = ET.fromstring(raw)
    except (ET.ParseError, ValueError): raise NotASave('BROKEN', p.name) from None
    if root.tag == 'Farmer': raise NotASave('NOT_FOUND', p.name)
    if root.tag != 'SaveGame' or child(root, 'player') is None or child(root, 'locations') is None: raise NotASave('NOT_A_SAVE', p.name)
    version = text(root, 'gameVersion') or text(root.find('player'), 'gameVersion')
    parts = [int(n) if n.isdigit() else 0 for n in version.split('.')[:2]] + [0, 0]
    if parts[0] != 1 or parts[1] != 6: raise NotASave('TOO_NEW' if parts[:2] > [1, 6] else 'TOO_OLD', version or '?')
    if farm_type(root) is None: raise NotASave('MODDED_FARM', text(root, 'whichFarm'))
    return root


def farm_type(root): return FARMS.get(text(root, 'whichFarm') or '0')


def info(root):
    """what the window shows before converting"""
    p = root.find('player')
    return {'farmer': text(p, 'name'), 'farm': text(p, 'farmName'), 'year': number(root, 'year', 1), 'season': text(root, 'currentSeason') or 'spring',
            'day': number(root, 'dayOfMonth', 1), 'money': number(p, 'money'), 'version': text(root, 'gameVersion'),
            'others': [text(f, 'name') for f in children(root, 'farmhands') if text(f, 'name')]}


# ---- converting ----
class Lost(dict):
    """what could not come along: (what, where) -> how often"""
    def __call__(self, what, where=''):
        name = next((k for k, v in PLACES.items() if v == where), 'the farm') if isinstance(where, int) else where
        self[(what, name)] = self.get((what, name), 0) + 1

    def lines(self):
        return ['%s%s%s' % (what, ' x%d' % n if n > 1 else '', ' (%s)' % where if where else '') for (what, where), n in self.items()]


def seasons_day(root):
    season = text(root, 'currentSeason').lower()
    return clamp(number(root, 'year', 1), 1, 65535), SEASONS.index(season) if season in SEASONS else 0, clamp(number(root, 'dayOfMonth', 1), 1, 28)


def upgrade(root):
    """the save fixes of 1.6.9 to 1.6.15 (SaveMigrator_1_6.cs) that change something the port keeps"""
    done, p = number(root, 'lastAppliedSaveFix', 98), root.find('player')
    extra = set()
    letters = {x.text for n in ('mailReceived', 'mailbox', 'mailForTomorrow') for x in children(p, n)}
    if done < 90 and 'museumCollectedRewardO_326_1' in letters: extra.add('HasDwarvishTranslationGuide')
    more = {}
    if done < 96:
        for letter, stat in (('JunimoKart', 'completedjunimokart'), ('Beat_PK', 'completedprairieking')):
            if any((s or '').split('%')[0] == letter for s in letters): more[stat] = 1
    return extra, more


def convert(root):
    """-> (the bytes of the farm file, what could not come along)"""
    lost = Lost()
    p = root.find('player')
    me = text(p, 'UniqueMultiplayerID') or '0'
    year, season, day = seasons_day(root)
    today = (year - 1) * 112 + season * 28 + day                     # days_played()
    kind = farm_type(root)
    size = T['farms'][kind]
    where = {}
    for l in root.find('locations'): where.setdefault(text(l, 'name'), l)
    world = World(lost)
    others = {text(f, 'UniqueMultiplayerID'): f for f in children(root, 'farmhands')}
    for f in others.values():
        if text(f, 'name'): lost('the co-op player ' + text(f, 'name'))
    farm = Farm(world, lost, others)
    ground = where.get('Farm')
    if ground is None: raise NotASave('BROKEN', 'Farm')
    farm.buildings(ground)
    farm.herd(ground, FARM, -1)

    # one cellar for each house: the farmer's own is the one that counts
    cellar = next((n for n, who in ((k, v.text) for k, v in pairs(root, 'cellarAssignments')) if who == me), '1')
    cellars = {'Cellar' if cellar == '1' else 'Cellar' + cellar: PLACES.get('Cellar')}
    spawned = {}
    for name, l in where.items():
        if name.startswith('Cellar'): loc = cellars.get(name)
        else: loc = PLACES.get(name)
        if loc is None:
            if name.startswith('Cellar'): continue                          # another player's: named with their cabin
            left = len(children(l, 'objects')) + len(children(l, 'furniture'))
            if left and name not in UNREACHED: lost('%d things' % left, name)
            continue
        world.place(l, loc, name)
        farm.characters(l, loc, me)
        spawned[loc] = u8(number(l, 'numberOfSpawnedObjectsOnMap'))

    stats = statistics(root, p)
    letters, more = upgrade(root)
    for k, v in more.items(): stats[k] = max(stats.get(k, 0), v)
    chunks = []
    put = lambda tag, *parts: chunks.append((tag, b''.join(parts)))
    house, island, town = where.get('FarmHouse'), where.get('IslandFarmHouse'), where.get('Town')

    put('WOBJ', world.objects_chunk())
    put('WTHR', bytes(weather(root)))
    flags = Flags(root, p, where, stats, letters)
    put('PROG', flags.chunk(lost))
    put('FORG', bytes(spawned.get(i, 0) for i in range(T['loc']['COUNT'])))
    put('TOPC', topics(p, lost))
    put('MAIL', *mail(p, world))
    put('MLOR', *notes(p))
    put('SHOP', shop(root, p, where, world, lost))
    put('FISH', fish(p, stats))
    fridge = lambda l: world.items(children(child(l, 'fridge'), 'items'), 'the fridge', 36) if l is not None and child(l, 'fridge') is not None else []
    junimo = [i for k, v in pairs(root, 'globalInventories') if k == 'JunimoChests' for i in v]
    put('CHST', *(b''.join(pack(i) for i in got) + bytes(n - len(got)) for got, n in ((world.items(junimo, 'the Junimo Chests', 9), 9), (fridge(house), 36), (fridge(island), 36))))
    put('CRFT', crafted(p))
    put('RECV', received(p))
    put('CANS', bytes(4))
    put('QLOG', quests(root, p, lost))
    put('MUSE', museum(where.get('ArchaeologyHouse'), lost))
    put('SHPD', counted(p, 'basicShipped', '<HI', 0xFFFFFFFF))
    put('SOIL', world.soil_chunk())
    put('MUSC', music(root, p))
    marriage, spouse, bonds = friends(p, me, today, lost, farm.kid_names)
    put('FRND', bonds)
    put('NPCS', hidden(root))
    put('CMBT', combat(p, world))
    put('MINE', mines(root, p, where))
    put('FURN', world.furniture_chunk())
    level = clamp(number(p, 'houseUpgradeLevel'), 0, 3)
    put('HOUS', struct.pack('<bbbbB', level, clamp(number(p, 'daysUntilHouseUpgrade', -1), -1, 3), clamp(number(town, 'daysUntilCommunityUpgrade') if town is not None else 0, 0, 3),
                            clamp(number(house, 'cribStyle', 1) if house is not None else 1, 0, 1), flag(island, 'visited') if island is not None else 0))
    put('DECO', walls(where, ground, farm, lost))
    put('FTYP', struct.pack('<BI', kind, clamp(stats.get('beachfarmspawns', 0), 0, WHITE)))
    put('LOOK', look(p, world))
    put('NEWG', newgame(root, p))
    put('BNDL', bundles(root, where.get('CommunityCenter'), lost))
    put('BLDG', farm.buildings_chunk([x.text for x in children(root, 'constructedBuildings')], flag(ground, 'greenhouseMoved')))
    put('POND', farm.ponds_chunk())
    put('JHUT', farm.huts_chunk())
    put('ANML', farm.animals_chunk(stats))
    put('FMON', b'\0')
    put('OPTS', bytes([1, 1, 1, 0, 1, 0, 1, 0, 1, 0, 0, 1, 0, 75, 100, 75, 90, 100]), struct.pack('<b', clamp(number(p, 'biteChime', -1), -1, 3)), bytes([0, *range(8), 0, 0, 0, 0, 100]))
    put('SPOR', orders(root, stats, world, lost, me))
    put('TRAN', b'\0')
    put('TIME', struct.pack('<I', clamp(number(p, 'millisecondsPlayed'), 0, WHITE)))
    put('PANT', farm.paint_chunk())
    done = [x.text == 'true' for x in children(root, 'raccoonBundles')] + [False, False]
    put('RACC', struct.pack('<HbBBI', clamp(number(root, 'timesFedRaccoons'), 0, 65535), clamp(number(root, 'seasonOfCurrentRaccoonBundle', -1), -1, 3), done[0], done[1],
                            clamp(number(root, 'daysPlayedWhenLastRaccoonBundleWasFinished'), 0, WHITE)))
    calls = {k: u8(number_of(v)) for k, v in pairs(p, 'callsReceived')}
    put('PHON', bytes(calls.get(c, 0) for c in T['calls']))
    style = number(p, 'bibberstyke') or number(p, 'bobberStyle')
    put('BOBR', struct.pack('<bB', clamp(style, 0, 38), flag(p, 'usingRandomizedBobber')))
    put('MARR', struct.pack('<BBi', marriage['roommate'], flag(p, 'divorceTonight'), marriage['birth']))
    put('SPSE', struct.pack('<h', next((clamp(number(c, 'daysAfterLastBirth', -1), -1, 32767) for l in where.values() for c in children(l, 'characters') if spouse and text(c, 'name') == spouse), -1)))
    put('CHLD', farm.kids_chunk(stats.get('timestossedbaby', 0)))
    put('PETS', farm.pets_chunk())
    put('HORS', farm.horses_chunk(text(p, 'horseName') or (farm.horses[0][2] if farm.horses else '')))
    squid = [stats.get('squidfestscore_%d_%d' % (d, year), 0) for d in (12, 13)]                # today's is the only one that is read again
    now = squid[day - 12] if season == 3 and day in (12, 13) else 0
    put('PFES', struct.pack('<BiiHHI', 0, days(p, 'lastDesertFestivalFishingQuest'), days(p, 'lastGotPrizeFromGil'), clamp(stats.get('goldentagsturnedin', 0), 0, 65535),
                            clamp(now, 0, 65535), today if now else 0))
    put('JOPK', prairie(child(p, 'JOTPKProgress')))
    put('JKRT', kart(root))
    limited = {k: number_of(v) for k, v in pairs(root, 'limitedNutDrops')}
    put('NUTS', bytes([14]), bytes(255 if flag(root, 'activatedGoldenParrot') else clamp(limited.get(n, 0), 0, 254) for n in NUTS))
    stands = world.pedestals
    shrine = PLACES.get('IslandShrine')
    put('PEDS', *(pack(stands.get((shrine, x, y))) for x, y in PEDESTALS))
    put('IGEM', bytes([clamp(number(root, 'currentGemBirdIndex'), 0, 3), next((i + 1 for i, n in enumerate(('IslandSouth', 'IslandNorth', 'IslandWest', 'IslandEast'))
                                                                                           if (bird := child(where.get(n, root), 'locationGemBird')) is not None and len(bird)), 0)]))
    put('ENCH', struct.pack('<I', clamp(stats.get('timesenchanted', 0), 0, WHITE)))
    put('JUKE', *(bytes([l + 1]) + short(t, 32) for l, t in world.jukeboxes.items() if l < 255 and t), b'\0')
    put('EMOT', bytes([7, 2, 12, 0, 9, 1, 13, 11]), struct.pack('<I', emotes(p)))
    put('CHAT', fixed(text(p, 'defaultChatColor'), 24))
    energy = real(p, 'stamina', 270)
    bed, at = PLACES.get(text(p, 'lastSleepLocation'), -1), point(p, 'lastSleepPoint')
    put('SLEP', struct.pack('<hBBhH', bed, u8(at[0]), u8(at[1]), s16(int(energy)), clamp(int(energy % 1 * 1000 + 0.5), 0, 999) if energy >= 0 else 0))
    put('SNAI', office(where.get('IslandFieldOffice'), world))
    put('SIGN', struct.pack('<H', len(world.signs)), *(struct.pack('<H', i) + short(t, 241) for i, t in enumerate(world.signs)))
    worn = next(iter(children(p, 'trinketItems') or children(p, 'trinketItem')), None)
    put('TRNK', pack(world.item(worn, 'the trinket')))
    back = world.items(children(root, 'returnedDonations'), 'Lost and Found', 72)
    put('LOST', bytes([0, len(back)]), *(pack(i) for i in back), bytes([flag(p, 'useSeparateWallets') and False, 0]))
    luck = real(root, 'dailyLuck') + (0.025 if flags.has('HasSpecialCharm') else 0)
    put('LUCK', struct.pack('<h', clamp(round(luck * 1000), -200, 200)))
    put('MANQ', bytes([len(world.dolls)]), *(pack(i) for d in world.dolls for i in d))
    put('MOVI', cinema(p, where))
    put('SLIM', farm.slimes_chunk())
    put('TAIL', tailored(p))
    put('PERF', struct.pack('<H', clamp(number(root, 'perfectionWaivers'), 0, 65535)))
    order = [y * 110 + x + 1 for x, y, _ in points(where.get('IslandWest'), 'terrainFeatures') if 0 <= x < 110 and 0 <= y < 110]
    put('FORD', struct.pack('<H%dH' % len(order), len(order), *order))

    body = bytearray(core(root, p, where, world, size, year, season, day, lost))
    for tag, data in chunks: body += tag.encode() + struct.pack('<I', len(data)) + data
    body[6:10] = struct.pack('<I', len(body))
    return b'SDWI' + struct.pack('<II', len(body), zlib.crc32(body)) + bytes(body), lost


UNREACHED = ('fishingGame', 'Temp', 'DesertFestival')           # the festival's own copy of the desert: what lies there is made anew
PEDESTALS = ((21, 27), (27, 27), (24, 28), (24, 25))


def wake(p, where):
    """(place, x, y, facing): where the farmer gets up. BedFurniture.ApplyWakeUpPosition and ShiftPositionForBed, FarmHouse.GetPlayerBedSpot"""
    name, (x, y) = text(p, 'lastSleepLocation'), point(p, 'lastSleepPoint')
    if name not in ('FarmHouse', 'IslandFarmHouse'): name, x = 'FarmHouse', -1
    loc = PLACES[name]
    things = [(*point(f, 'tileLocation'), T['furniture'].get(text(f, 'itemId'), ('', ''))[0]) for f in children(where[name], 'furniture')] if name in where else []
    beds = [t for t in things if t[2].startswith('bed')]
    bed = next((b for b in beds if b[0] <= x < b[0] + (3 if b[2] == 'bed double' else 2) and b[1] <= y < b[1] + 4), None)
    if not bed and name == 'IslandFarmHouse': return loc, clamp(x, 1, 200) * 16 + 8, clamp(y, 1, 200) * 16 + 16, 0
    if not bed:                                                              # not in a bed: the farmer's own, or the door if there is none
        level = clamp(number(p, 'houseUpgradeLevel'), 0, 3)
        bed = next((b for b in beds if b[2] == ('bed double' if level else 'bed')), None)
        if not bed: return loc, (3, 9, 27, 27)[level] * 16 + 8, (11, 11, 30, 30)[level] * 16 + 16, 0
    x, y, face = int(bed[0]), int(bed[1]) + 1, 1
    if bed[2] != 'bed double' and (any((ox, oy) == (x - 1, y) for ox, oy, _ in points(where[name], 'objects')) or any(k != 'rug' and (fx, fy) == (x - 1, y) for fx, fy, k in things)):
        x, face = x + 1, 3                                                   # something stands on its left
    return loc, x * 16 + 8, y * 16 + 16, face


def core(root, p, where, world, size, year, season, day, lost):
    xp = [number_of(x) for x in children(p, 'experiencePoints')] + [0] * 6
    most, energy = clamp(number(p, 'maxStamina', 270), 1, 65535), number(p, 'stamina', 270)
    top, health = clamp(number(p, 'maxHealth', 100), 1, 65535), number(p, 'health', 100)
    slots = children(p, 'items')
    room = 12 if len(slots) <= 12 else 24 if len(slots) <= 24 else 36
    bag = [world.item(e, 'the bag') for e in slots[:36]]
    for _ in world.items(slots[36:], 'the bag', len(slots)): lost('an item too many', 'the bag')                        # a larger bag of a mod
    bag += [None] * (36 - len(bag))
    can = next((e for e in slots if e.get(TYPE) == 'WateringCan'), None)
    bed, x, y, face = wake(p, where)
    out = [b'SDWV', struct.pack('<HI', 11, 0), struct.pack('<BHBBHBI', bed, year, season, day, 600, flag(root, 'isRaining'), clamp(number(p, 'money'), 0, WHITE)),
           struct.pack('<5I', *(clamp(xp[i], 0, WHITE) for i in (0, 3, 2, 1, 4))),
           struct.pack('<HHHHBBB', clamp(energy, 0, most), most, clamp(health, 1, top), top, clamp(number(can, 'WaterLeft', 40) if can is not None else 40, 0, 100), 0, room),
           struct.pack('<HHB', x, y, face), *(pack(i, True) for i in bag),
           struct.pack('<HH', size['w'], size['h'])]
    grid = [bytes(7)] * (size['w'] * size['h'])
    for (tx, ty), t in world.soil.get(FARM, {}).items():
        if tx < size['w'] and ty < size['h']: grid[ty * size['w'] + tx] = t
        else: lost('hoed soil outside the farm')
    out += grid
    bits = 0
    for x in children(p, 'professions'):
        n = number_of(x)
        if 0 <= n < 30: bits |= 1 << n
    out.append(struct.pack('<II', (number(root, 'uniqueIDForThisGame') & WHITE) or 1, bits))
    return b''.join(out)


def weather(root):
    now, island = {}, {}
    for k, v in pairs(root, 'locationWeather'):
        if k == 'Default': now = v
        elif k == 'Island': island = v
    code = lambda e, n, d='Sun': WEATHER.index(w) if (w := (text(e, n) if e is not None and not isinstance(e, dict) else '') or d) in WEATHER else 0
    old = 'Rain' if flag(root, 'isRaining') else 'Snow' if flag(root, 'isSnowing') else 'Wind' if flag(root, 'isDebrisWeather') else 'Sun'
    return code(now, 'weather', old), WEATHER.index(t) if (t := text(root, 'weatherForTomorrow')) in WEATHER else 0, code(island, 'weather'), code(island, 'weatherForTomorrow')


def mail(p, world):
    box = [x.text or '' for x in children(p, 'mailbox')]
    soon = [x.text or '' for x in children(p, 'mailForTomorrow')]
    yield bytes([min(len(box), 48), min(len(soon), 48)])
    for k in box[:48]: yield fixed(k, 44)
    for k in soon[:48]: yield fixed(k.replace('%&NL&%', ''), 44) + bytes(['%&NL&%' in k])
    yield pack(world.item(child(p, 'recoveredItem'), 'the mailbox'))


def shop(root, p, where, world, lost):
    dish = child(root, 'dishOfTheDay')
    out = [struct.pack('<HB', object_id(text(dish, 'itemId')) if dish is not None else 0, u8(number(dish, 'stack', 1)) if dish is not None else 0),
           pack(world.item(child(p, 'toolBeingUpgraded'), 'the blacksmith')), struct.pack('<bB', s8(number(p, 'daysLeftForToolUpgrade')), 0)]
    for name in ('SeedShop', 'FishShop'):
        l = where.get(name)
        sell = world.items(children(l, 'itemsFromPlayerToSell') if l is not None else [], name, 11)
        wait = world.items(children(l, 'itemsToStartSellingTomorrow') if l is not None else [], name, 48)
        out += [bytes([len(sell), len(wait)]), *(pack(i) + struct.pack('<H', i.count) for i in sell), *(pack(i) for i in wait)]
    return b''.join(out)


def two(v):
    """an int[] value: its first two numbers"""
    n = [number_of(x) for x in v]
    return (n + [0, 0])[:2]


def qualified(k):
    """'(O)24' or '24' -> (kind, id), (0, 0) if the port does not have it"""
    t, _, sid = k[1:].partition(')') if k.startswith('(') else ('O', '', k)
    return (KIND[t], IDS[t][sid]) if t in KIND and sid in IDS[t] else (0, 0)


def fish(p, stats):
    rows = []
    for k, v in pairs(p, 'fishCaught'):
        kind, id = qualified(k)
        if kind: rows.append(struct.pack('<BHii', kind, id, *(s32(n) for n in two(v))))
    rows = rows[:256]
    return struct.pack('<H', len(rows)) + b''.join(rows) + struct.pack('<3I', *(clamp(stats.get(k, 0), 0, WHITE) for k in ('timesfished', 'precisefishcaught', 'fishingtreasures')))


def crafted(p):
    eaten = {k: number_of(v) for k, v in pairs(p, 'recipesCooked')}
    rows = []
    for name, v in pairs(p, 'craftingRecipes'):
        if name in T['crafting'] and number_of(v) > 0: rows.append(b'\0' + short(name, 48) + struct.pack('<I', clamp(number_of(v), 0, WHITE)))
    for name in T['cooking']:
        n = eaten.get(T['dish'][name], 0)
        if n > 0: rows.append(b'\1' + short(name, 48) + struct.pack('<I', clamp(n, 0, WHITE)))
    return struct.pack('<H', len(rows)) + b''.join(rows)


def received(p):
    rows = [struct.pack('<HHB', object_id(k), clamp(number_of(v), 0, 65535), 0) for k, v in pairs(p, 'mineralsFound') if object_id(k)]
    rows += [struct.pack('<HHB', object_id(k), clamp(two(v)[0], 0, 65535), 1) for k, v in pairs(p, 'archaeologyFound') if object_id(k)]
    return bytes([min(len(rows), 160), 0]) + b''.join(rows[:160])


def counted(p, name, form, most):
    rows = [struct.pack(form, object_id(k), clamp(number_of(v), 0, most)) for k, v in pairs(p, name) if object_id(k)]
    return struct.pack('<H', len(rows)) + b''.join(rows)


def museum(l, lost):
    rows = []
    for x, y, v in points(l, 'museumPieces'):
        id = object_id(v.text)
        if id and 0 <= x < 256 and 0 <= y < 256 and len(rows) < 255: rows.append(struct.pack('<BBH', x, y, id))
        else: lost('a museum piece', 'the museum')
    return bytes([len(rows)]) + b''.join(rows)


def music(root, p):
    dry = {k: clamp(number(v, 'monthlyNonRainyDayCount'), 0, 28) for k, v in pairs(root, 'locationWeather')}
    heard = [x.text for x in children(p, 'songsHeard') if x.text and len(x.text.encode()) < 32]
    heard = list(dict.fromkeys(heard))[:160]
    return struct.pack('<bbB', dry.get('Default', 0), dry.get('Island', 0), len(heard)) + b''.join(short(t, 32) for t in heard)


def hidden(root):
    rows = {}
    for l in root.find('locations'):
        for c in children(l, 'characters'):
            n = text(c, 'name')
            if n in T['villagers'] and (flag(c, 'isInvisible') or number(c, 'daysUntilNotInvisible') > 0):
                rows[n] = fixed(n, 24) + struct.pack('<Bb', flag(c, 'isInvisible'), clamp(number(c, 'daysUntilNotInvisible'), 0, 127))
    order = [text(c, 'name') for l in root.find('locations') for c in children(l, 'characters')]         # who stands behind whom in each place's list
    order = [n for n in order if n in T['villagers']][:48]                                  # npc.h NPC_MAX
    return bytes([len(rows)]) + b''.join(rows.values()) + bytes([len(order)]) + b''.join(fixed(n, 24) for n in order)


def combat(p, world):
    out = [pack(world.item(child(p, k), 'worn things')) for k in ('leftRing', 'rightRing', 'boots')]
    gone = world.items(children(p, 'itemsLostLastDeath'), 'lost things', 3)
    kills = [(k, number_of(v)) for k, v in pairs(child(p, 'stats'), 'specificMonstersKilled') if number_of(v) > 0][:64]
    out += [b'\0', bytes([len(gone)]), *(pack(i) for i in gone), bytes([len(kills)])]
    out += [short(k, 32) + struct.pack('<I', n) for k, n in kills]
    return b''.join(out)


def mines(root, p, where):
    mine = where.get('Mine')
    boulder = any(text(v, 'itemId') == '78' and flag(v, 'bigCraftable') for *_, v in points(mine, 'objects'))
    rows = []
    for k, v in pairs(root, 'mine_permanentMineChanges'):
        rows.append(struct.pack('<ibbbb', s32(whole(k)), *(s8(number(v, n)) for n in ('platformContainersLeft', 'chestsLeft', 'coalCartsLeft', 'elevator'))))
    empty = [struct.pack('<i', s32(whole(k))) for k, v in pairs(p, 'chestConsumedLevels') if v.text == 'true']
    return (struct.pack('<iiBBBH', s32(number(root, 'mine_lowestLevelReached')), s32(number(p, 'timesReachedMineBottom')), flag(root, 'mineShrineActivated'),
                        flag(root, 'toggleMineShrineOvernight'), not boulder, min(len(rows), 512)) + b''.join(rows[:512]) + struct.pack('<H', min(len(empty), 512)) + b''.join(empty[:512]))


def walls(where, ground, farm, lost):
    rooms = [(PLACES[n], l) for n, l in where.items() if n in PLACES and (child(l, 'appliedWallpaper') is not None or child(l, 'appliedFloor') is not None)]
    for b in children(ground, 'buildings'):
        i = child(b, 'indoors')
        if i is not None and text(i, 'uniqueName') in farm.inside: rooms.append((farm.inside[text(i, 'uniqueName')], i))
    rows = []
    for loc, l in rooms:
        for floor, name, k in ((0, 'appliedWallpaper', 'WP'), (1, 'appliedFloor', 'FL')):
            for room, v in pairs(l, name):
                id = IDS[k].get(v.text or '')
                if id is None: lost('a wallpaper or floor (%s)' % v.text, loc)
                elif len(room.encode()) < 24: rows.append(struct.pack('<BBH', loc, floor, id) + fixed(room, 24))
    return struct.pack('<H', min(len(rows), 512)) + b''.join(rows[:512])


def packed(c, default=0xFF000000): return default if c is None else 0xFF000000 | c[2] << 16 | c[1] << 8 | c[0]


def look(p, world):
    kind = text(p, 'whichPetType') or ('Cat' if flag(p, 'catPerson', True) else 'Dog')
    female = (text(p, 'Gender') or text(p, 'gender')) in ('Female', '1')
    shirt, pants, hat = (world.item(child(p, k), 'the clothes') for k in ('shirtItem', 'pantsItem', 'hat'))
    dye = lambda e, d: packed(color(e, 'clothesColor'), d) if e is not None else d
    return (fixed(text(p, 'name'), 48) + fixed(text(p, 'farmName'), 48) + fixed(text(p, 'favoriteThing'), 48) + fixed(kind if kind in T['pets'] else 'Cat', 12) +
            fixed(text(p, 'whichPetBreed') or '0', 4) +
            struct.pack('<BBhbBIIHHIIBH', female, clamp(number(p, 'skin'), 0, 23), clamp(number(p, 'hair'), 0, 32767), clamp(number(p, 'accessory', -1), -1, 29), u8(number(p, 'shoes', 12)),
                        packed(color(p, 'hairstyleColor')), packed(color(p, 'newEyeColor')), shirt.id if shirt and shirt.kind == SHIRT else 0xFFFF, pants.id if pants and pants.kind == PANTS else 0xFFFF,
                        dye(child(p, 'shirtItem'), WHITE), dye(child(p, 'pantsItem'), packed(color(p, 'pantsColor'))), HAT if hat and hat.kind == HAT else 0, hat.id if hat and hat.kind == HAT else 0))


def newgame(root, p):
    who = number(p, 'UniqueMultiplayerID') & 0xFFFFFFFFFFFFFFFF
    return struct.pack('<BBbBQ', clamp(round(real(p, 'difficultyModifier', 1) * 4), 1, 4), text(root, 'shuffleMineChests') == 'Remixed', clamp(number(root, 'visitsUntilY1Guarantee', -1), -1, 127),
                       flag(root, 'useLegacyRandom'), who) + fixed(text(root, 'samBandName') or 'The Alfalfas', 64)


def prairie(e):
    """the game of Journey of the Prairie King that waits in the machine (JOTPKProgress)"""
    if e is None: return b'\0'
    n = lambda k, lo, hi: clamp(number(e, k), lo, hi)
    held = number(e, 'heldItem', -100)
    chances = [v for c in children(e, 'monsterChances')[:7] for v in (real(c, 'X'), real(c, 'Y'))]
    return (struct.pack('<BBBHBBBhIIHBbBi', 1, flag(e, 'spreadPistol'), flag(e, 'died'), n('bulletDamage', 0, 99), n('fireSpeedLevel', 0, 255), n('ammoLevel', 0, 255), n('runSpeedLevel', 0, 255),
                        n('lives', -32768, 32767), n('coins', 0, WHITE), n('score', 0, WHITE), n('whichRound', 0, 65535), n('whichWave', 0, 13), held if 0 <= held <= 10 else -100, n('world', 0, 2),
                        s32(number(e, 'waveTimer'))) + struct.pack('<14f', *(chances + [0.0] * 14)[:14]))


def kart(root):
    board = child(root, 'junimoKartLeaderboards')
    rows = [fixed(text(e, 'name') or text(e, 'Name'), 48) + struct.pack('<i', s32(number(e, 'score') or number(e, 'Score'))) for e in (children(board, 'entries') if board is not None else [])][:10]
    return bytes([len(rows)]) + b''.join(rows)


def emotes(p):
    from people import EMOTES
    return sum(1 << EMOTES.index(k) for k, v in pairs(p, 'performedEmotes') if k in EMOTES and v.text == 'true')


def office(l, world):
    if l is None: return bytes(4)
    given = [x.text == 'true' for x in children(l, 'piecesDonated')]
    done = sum(flag(l, n) << i for i, n in enumerate(('centerSkeletonRestored', 'snakeRestored', 'batRestored', 'frogRestored', 'plantsRestoredLeft', 'plantsRestoredRight')))
    left = world.items(children(l, 'uncollectedRewards'), 'the field office', 12)
    return struct.pack('<HBB', sum(g << i for i, g in enumerate(given[:11])), done, len(left)) + b''.join(pack(i) for i in left)


def cinema(p, where):
    seen, l = {}, where.get('MovieTheater')
    for place in where.values():
        for c in children(place, 'characters'):
            w = number(c, 'lastSeenMovieWeek', -1)
            if w >= 0 and text(c, 'name') in T['villagers']: seen[text(c, 'name')] = w
    rows = list(seen.items())[:48]
    return struct.pack('<iihB', s32(number(p, 'theaterBuildDate', -1)), s32(number(l, 'dayFirstEntered', -1)) if l is not None else -1, clamp(number(p, 'lastSeenMovieWeek', -1), -1, 32767), len(rows)) + \
        b''.join(fixed(n, 24) + struct.pack('<h', clamp(w, 0, 32767)) for n, w in rows)


def tailored(p):
    from people import tailored_item
    rows = {}
    for k, v in pairs(p, 'tailoredItems'):
        got = tailored_item(k)
        if got: rows[got] = clamp(rows.get(got, 0) + number_of(v), 0, 65535)
    return struct.pack('<H', len(rows)) + b''.join(struct.pack('<BHH', *k, n) for k, n in rows.items())


def file_name(root):
    """Hill_123456789.farm: the same for the same farm, in letters that each memory stick can keep"""
    name = re.sub(r'[^A-Za-z0-9 -]+', '', text(root.find('player'), 'farmName')).strip()[:20].strip() or 'Farm'
    return '%s_%s.farm' % (name, re.sub(r'\D', '', text(root, 'uniqueIDForThisGame'))[:20] or '0')


def main(a):
    as_json = a[:1] == ['--json']
    a = a[as_json:]
    if not 1 <= len(a) <= 2: sys.exit(__doc__)
    try:
        root = load(a[0])
        out = {**info(root), 'lost': []}
        if len(a) > 1:
            data, lost = convert(root)
            to = Path(a[1])
            if to.is_dir(): to = to / file_name(root)
            new = to.with_name(to.name + '.tmp')                              # never half a file under the right name
            new.write_bytes(data)
            new.replace(to)
            out.update(file=str(to), lost=lost.lines())
    except NotASave as x:
        if as_json: return print(json.dumps({'problem': str(x)}))
        sys.exit(str(x))
    if as_json: return print(json.dumps(out))
    print('%(farmer)s, %(farm)s Farm, year %(year)d, %(season)s %(day)d, %(money)d g, version %(version)s' % out)
    if 'file' in out: print(out['file'], *('  not transferred: ' + l for l in out['lost']), sep='\n')


if __name__ == '__main__': main(sys.argv[1:])
