#!/usr/bin/env python3
"""sample.py: made-up saves in the form of the PC version, for test.py and the emulator test. Nothing in them is from the game but
the numbers of things.
    python3 tools/pcsave/sample.py full|large|some <out.farm>      converted: full is fuller than anybody's farm, large is about
                                                                   the largest that a PSP-1000 can save"""
import sys
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
from items import T

XSI = 'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema"'


def el(tag, *inside, type=None, **fields):
    """el('Item', itemId=24, type='Object') -> its XML; a field that is a list or XML stands for itself"""
    body = ''.join(i if isinstance(i, X) else escape(str(i)) for i in inside) + ''.join(field(k, v) for k, v in fields.items())
    return X('<%s%s>%s</%s>' % (tag, ' xsi:type="%s"' % type if type else '', body, tag))


class X(str): pass


def field(k, v):
    if isinstance(v, X): return '<%s>%s</%s>' % (k, v, k)
    if isinstance(v, bool): v = str(v).lower()
    if isinstance(v, (list, tuple)): return '<%s>%s</%s>' % (k, ''.join(v), k)
    if isinstance(v, dict): return '<%s>%s</%s>' % (k, ''.join(field(a, b) for a, b in v.items()), k)
    return '<%s>%s</%s>' % (k, escape(str(v)), k)


def join(parts): return X(''.join(parts))
def strings(*s): return join(el('string', i) for i in s)
def ints(*n): return join(el('int', i) for i in n)
def table(pairs, key='string', value='int'):
    return join('<item><key>%s</key><value>%s</value></item>' % (el(key, k), v if isinstance(v, X) else el(value, v)) for k, v in pairs)
def spot(x, y): return X('<Vector2><X>%d</X><Y>%d</Y></Vector2>' % (x, y))
def ground(things): return join('<item><key>%s</key><value>%s</value></item>' % (spot(x, y), t) for (x, y), t in things.items())


NONE = X('<Item xsi:nil="true" />')


def thing(id, stack=1, tag='Item', type='Object', **more):
    return el(tag, type=type, **{'itemId': id, 'stack': stack, 'price': T['price'].get(str(id), 0), **more})


def put(id, type='Object', **more): return thing(id, 1, 'Object', type, **more)
def craft(id, type='Object', **more): return put(id, type, bigCraftable=True, **more)
def chest(id, items, **more): return craft(id, 'Chest', playerChest=True, items=join(items), **more)
def place(name, type=None, tag='GameLocation', **more): return el(tag, type=type, name=name, **more)
def animal(kind, i, building='', **more):
    return el('FarmAnimal', **{'type_': 0, 'name': 'Animal %d' % i, 'myID': 7000 + i, 'age': 90, 'daysOwned': 90, 'friendshipTowardFarmer': 900, 'happiness': 200,
                               'fullness': 200, 'ownerID': 77, **more}).replace('<type_>0</type_>', '<type>%s</type>' % kind)


def herd(animals): return X('<SerializableDictionaryOfInt64FarmAnimal>%s</SerializableDictionaryOfInt64FarmAnimal>' % ''.join(
    '<item><key><long>%d</long></key><value>%s</value></item>' % (n, a) for n, a in animals))


def building(kind, x, y, indoors=None, **more):
    fields = {'id': '%s-%d-%d' % (kind, x, y), 'buildingType': kind, 'tileX': x, 'tileY': y, 'daysOfConstructionLeft': 0, 'daysUntilUpgrade': 0, **more}
    return X('<Building>%s%s</Building>' % (''.join(field(k, v) for k, v in fields.items()), indoors or ''))


def save(player=None, farm=None, house=None, places=(), **root):
    """a farm on the first day of its first spring, with what the arguments change"""
    p = {'name': 'Ann', 'farmName': 'Hill', 'favoriteThing': 'Tea', 'UniqueMultiplayerID': 77, 'money': 500, 'stamina': 270, 'maxStamina': 270, 'health': 100, 'maxHealth': 100,
         'items': join([thing(24, 3)] + [NONE] * 11), 'experiencePoints': ints(0, 0, 0, 0, 0, 0), 'gameVersion': '1.6.15', 'whichPetType': 'Cat', **(player or {})}
    r = {'gameVersion': '1.6.15', 'whichFarm': 0, 'year': 1, 'currentSeason': 'spring', 'dayOfMonth': 2, 'uniqueIDForThisGame': 123456789, 'lastAppliedSaveFix': 98, **root}
    where = [place('Farm', 'Farm', **(farm or {})), place('FarmHouse', 'FarmHouse', **(house or {})), *places]
    return ('<?xml version="1.0" encoding="utf-8"?><SaveGame %s>%s</SaveGame>' % (
        XSI, field('player', p) + field('locations', where) + ''.join(field(k, v) for k, v in r.items()))).encode()


def some():
    """a little of most things"""
    barn = building('Barn', 20, 20, el('indoors', type='AnimalHouse', name='Barn', uniqueName='Barn1', animals=herd([(71, animal('Goat', 71)), (72, animal('Pig', 72))]), objects=ground({(4, 5): craft('12', name='Keg')})))
    things = {(60, 20): chest('130', [thing(24, 5, quality=2), thing('348', 2, preserve='Wine', preservedParentSheetIndex='398', price=240)], playerChoiceColor=dict(R=255, G=40, B=9)), (61, 20): craft('13', name='Furnace')}
    return save(player={'items': join([thing(24, 9), NONE, thing('880', type='CombinedRing', combinedRings=join([el('Ring', itemId='520'), el('Ring', itemId='521')]))]),
                        'mailReceived': strings('ccPantry', 'JunimoKart'), 'friendshipData': table((v, el('Friendship', Points=700, GiftsThisWeek=1, Status='Friendly')) for v in T['villagers'])},
                farm={'buildings': barn, 'objects': ground(things)}, year=3, dayOfMonth=12, currentSeason='fall')


def full(sheds=50, towns=5, island=70):
    """more of everything than the port has room for: objects, chests, animals, buildings, furniture, quests, marks, letters"""
    ids = [k for k in T['items']['O'] if k.isdigit() and T['category'].get(k, 0) != -999 and T['price'].get(k, 0) > 0]
    stuff = lambda n, k: [thing(ids[(n * 7 + i) % len(ids)], 1 + (n + i) % 999, quality=(0, 1, 2, 4)[i % 4]) for i in range(k)]
    machines = [k for k in ('12', '13', '15', '16', '17', '19', '20', '24', '25') if k in T['items']['BC']]
    big = lambda n: {(x, y): chest('130', stuff(n + x * 20 + y, 36), playerChoiceColor=dict(R=x * 9, G=y * 9, B=n)) if (x + y) % 9 == 0 else craft(machines[(x + y) % len(machines)])
                     for x in range(1, 18) for y in range(4, 16)}
    built, n = [], 0
    for i in range(44):
        built.append(building('Deluxe Barn', 0, 0, el('indoors', type='AnimalHouse', name='Deluxe Barn', uniqueName='Deluxe Barn%d' % i, animals=herd(
            (7000 + n + k, animal(('Brown Cow', 'Goat', 'Sheep', 'Pig')[k % 4], n + k)) for k in range(12)))))
        n += 12
    for i in range(sheds):
        built.append(building('Big Shed', 0, 0, el('indoors', type='Shed', name='Big Shed', uniqueName='Big Shed%d' % i, objects=ground(big(i * 5)))))
    at = [(x, y) for y in range(8, 60, 4) for x in range(3, 75, 7)]
    built = [X(b.replace('<tileX>0</tileX><tileY>0</tileY>', '<tileX>%d</tileX><tileY>%d</tileY>' % at[i]).replace('-0-0<', '-%d-%d<' % at[i])) for i, b in enumerate(built)]
    crops = {(x, y): el('TerrainFeature', type='HoeDirt', state=1, crop=X('<phaseDays>%s</phaseDays><currentPhase>1</currentPhase><dayOfCurrentPhase>1</dayOfCurrentPhase><seedIndex>472</seedIndex><netSeedIndex>472</netSeedIndex>'
                                                                         '<indexOfHarvest>24</indexOfHarvest>' % ints(1, 1, 1, 1, 99999))) for y in range(5, 60) for x in range(3, 77)}
    island = {(x, y): put('388') if (x + y) % 2 else chest('BigChest', stuff(x * y, 70)) for x in range(20, 20 + island) for y in range(20, 80)}
    town = [place(p, objects=ground({(x, y): craft('13') for x in range(4, 50) for y in range(4, 40)})) for p in ('Forest', 'Mountain', 'Beach', 'Desert', 'Railroad')[:towns]]
    villagers = T['villagers']
    return save(player={'name': 'Bartholomew-Maximilian the Third', 'farmName': '\u6a4b\u672c\u8fb2\u5834\u6a4b\u672c\u8fb2\u5834\u6a4b\u672c\u8fb2\u5834\u6a4b\u672c\u8fb2\u5834\u6a4b\u672c\u8fb2\u5834', 'money': 2147483647, 'houseUpgradeLevel': 3,
                        'items': join(stuff(3, 36)), 'experiencePoints': ints(*[2000000000] * 6), 'mailReceived': strings(*('mark%d' % i for i in range(5000))),
                        'mailbox': strings(*['Robin'] * 90), 'mailForTomorrow': strings(*['Lewis%&NL&%'] * 90), 'eventsSeen': strings(*map(str, range(900000, 902000))),
                        'friendshipData': table((v, el('Friendship', Points=2500, GiftsThisWeek=1, Status='Friendly')) for v in villagers),
                        'basicShipped': table((i, 2000000000) for i in ids), 'fishCaught': table((('(O)' + f, X('<ArrayOfInt>%s</ArrayOfInt>' % ints(999, 60))) for f in T['fish'])),
                        'craftingRecipes': table((r, 5000) for r in T['crafting']), 'cookingRecipes': table((r, 0) for r in T['cooking']),
                        'recipesCooked': table((d, 5000) for d in T['dish'].values())},
                farm={'buildings': join(built), 'terrainFeatures': ground(crops)}, house={'furniture': join(
                    el('Furniture', itemId='1120', furniture_type=11, tileLocation=X('<X>%d</X><Y>%d</Y>' % (i % 60, i // 60)), heldObject=X('')) for i in range(2300))},
                places=[place('IslandWest', 'IslandWest', objects=ground(island)), *town], year=99, dayOfMonth=27, currentSeason='winter')


def large(): return full(10, 5, 10)


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] not in ('full', 'large', 'some'): sys.exit(__doc__)
    import xml.etree.ElementTree as ET
    from convert import convert
    Path(sys.argv[2]).write_bytes(convert(ET.fromstring(globals()[sys.argv[1]]()))[0])
