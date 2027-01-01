#!/usr/bin/env python3
"""test.py: the special cases of tools/pcsave, each with a save made for it (sample.py). Run by tests/run.sh; needs neither the
game nor anybody's save. What each part of a save becomes is in README.md; decode.py reads the results back."""
import struct, sys, tempfile, unittest, zlib
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import convert as C
import sample as S
from items import IDS, T
from sample import X, animal, building, chest, craft, el, field, ground, herd, ints, join, place, put, save, strings, table, thing

OBJ, FARM = IDS['O'], T['places']['Farm']


def farm(**a):
    data, lost = C.convert(ET.fromstring(save(**a)))
    return Farm(data), lost.lines()


class Farm:
    """the parts of a farm file, still as bytes"""
    def __init__(self, data):
        self.data, self.body = data, data[12:]
        assert data[:4] == b'SDWI' and struct.unpack_from('<II', data, 4) == (len(self.body), zlib.crc32(self.body))
        assert self.body[:4] == b'SDWV' and struct.unpack_from('<I', self.body, 6)[0] == len(self.body)
        self.parts, at = {}, self.body.index(b'WOBJ')
        while at < len(self.body):
            tag, n = self.body[at:at + 4].decode(), struct.unpack_from('<I', self.body, at + 4)[0]
            self.parts[tag] = self.body[at + 8:at + 8 + n]
            at += 8 + n
        assert at == len(self.body)

    def objects(self):
        """(kind, place, x, y) -> the fields of a WObj"""
        b, at, out = self.parts['WOBJ'], 2, {}
        for _ in range(struct.unpack_from('<H', b)[0]):
            kind, loc, x, y, w, h, flags, stage, id, a, bb, hp, minutes = struct.unpack_from('<8BHhhhi', b, at)
            at += 20
            held = b[at]
            at += 12 if held else 1
            out[kind, loc, x, y] = dict(id=id, a=a, b=bb, hp=hp, minutes=minutes, flags=flags, stage=stage, held=held)
        return out

    def marks(self):
        n, = struct.unpack_from('<H', self.parts['PROG'])
        return struct.unpack_from('<%dI' % n, self.parts['PROG'], 2)

    def money(self): return struct.unpack_from('<I', self.body, 10 + 8)[0]


class Files(unittest.TestCase):
    """what somebody may pick"""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / 'Hill_123456789'
        self.dir.mkdir()
        self.main = self.dir / self.dir.name
        self.main.write_bytes(save())

    def tearDown(self): self.tmp.cleanup()

    def refused(self, code, path=None):
        with self.assertRaises(C.NotASave) as e: C.load(path or self.dir)
        self.assertEqual(e.exception.args[0], code)

    def test_folder_file_and_info(self):
        (self.dir / 'SaveGameInfo').write_bytes(b'<Farmer />')
        for p in (self.dir, self.main, self.dir / 'SaveGameInfo'): self.assertEqual(C.info(C.load(p))['farm'], 'Hill')

    def test_backups_are_not_taken(self):
        for n in ('_old', '_SVBAK', '_SVEMERG', '.bak'): (self.dir / (self.dir.name + n)).write_bytes(save(player={'farmName': 'Old'}) + b' ' * 90000)
        (self.dir / 'SaveGameInfo_old').write_bytes(b' ' * 99999)
        self.assertEqual(C.info(C.load(self.dir))['farm'], 'Hill')

    def test_a_renamed_folder(self):
        self.main.write_bytes(save() + b' ' * 60000)
        self.dir = self.dir.rename(self.dir.with_name('my farm (copy)'))
        self.assertEqual(C.info(C.load(self.dir))['farm'], 'Hill')

    def test_byte_order_mark_and_compressed(self):
        self.main.write_bytes(b'\xef\xbb\xbf' + save())
        self.assertEqual(C.info(C.load(self.dir))['farmer'], 'Ann')
        for level in (1, 6, 9):
            self.main.write_bytes(zlib.compress(save(), level))
            self.assertEqual(C.info(C.load(self.dir))['farmer'], 'Ann')

    def test_what_is_no_save(self):
        self.refused('NOT_FOUND', self.dir.parent)                                        # the folder of all saves
        self.refused('NOT_FOUND', self.dir / 'nothing')
        for data, code in ((b'', 'NOT_A_SAVE'), (b'MZ\0\0', 'NOT_A_SAVE'), (b'<html></html>', 'NOT_A_SAVE'), (save()[:900], 'BROKEN'), (zlib.compress(save())[:200], 'BROKEN'),
                           (b'<SaveGame></SaveGame>', 'NOT_A_SAVE'), (b'<Farmer><name>Ann</name></Farmer>', 'NOT_FOUND'), (bytes(5000), 'NOT_A_SAVE')):
            self.main.write_bytes(data)
            self.refused(code)

    def test_versions(self):
        for v, code in (('1.5.6', 'TOO_OLD'), ('1.4', 'TOO_OLD'), ('1.7.0', 'TOO_NEW'), ('2.0', 'TOO_NEW')):
            self.main.write_bytes(save(gameVersion=v))
            self.refused(code)
        for v in ('1.6.0', '1.6.8', '1.6.15', '1.6.15.24356'):
            self.main.write_bytes(save(gameVersion=v))
            self.assertEqual(C.info(C.load(self.dir))['version'], v)

    def test_farm_types(self):
        for f in T['farms']:
            self.main.write_bytes(save(whichFarm=f['id']))
            self.assertEqual(struct.unpack_from('<B', Farm(C.convert(C.load(self.dir))[0]).parts['FTYP'])[0], T['farms'].index(f))
        self.main.write_bytes(save(whichFarm='FlashShifter.GrandpasFarm'))
        self.refused('MODDED_FARM')


class People(unittest.TestCase):
    def test_a_new_farm(self):
        f, lost = farm()
        self.assertEqual((f.money(), lost), (500, []))
        self.assertEqual(len(f.parts), 69)

    def test_long_and_foreign_names(self):
        f, _ = farm(player={'name': '\u6a4b\u672c' * 20, 'farmName': 'Caf\u00e9 <&> "x"', 'favoriteThing': '\U0001f600' * 30})
        name, hill, thing_ = (f.parts['LOOK'][i:i + 48].split(b'\0')[0].decode() for i in (0, 48, 96))    # decode: no character is cut in two
        self.assertEqual((name, hill), (('\u6a4b\u672c' * 20)[:len(name)], 'Caf\u00e9 <&> "x"'))
        self.assertTrue(len(name) >= 15 and set(thing_) == {'\U0001f600'})

    def test_skills_are_in_another_order(self):
        """experiencePoints: farming, fishing, foraging, mining, combat, luck; the port: farming, mining, foraging, fishing, combat"""
        f, _ = farm(player={'experiencePoints': ints(1, 2, 3, 4, 5, 6)})
        at = 10 + struct.calcsize('<BHBBHBI')
        self.assertEqual(struct.unpack_from('<5I', f.body, at), (1, 4, 3, 2, 5))

    def test_the_first_day_is_one(self):
        """WorldDate counts from 0, the port's days from 1"""
        date = lambda y, s, d: X('<WorldDate><Year>%d</Year><Season>%s</Season><DayOfMonth>%d</DayOfMonth></WorldDate>' % (y, s, d))
        f, _ = farm(player={'lastDesertFestivalFishingQuest': date(1, 'spring', 1), 'lastGotPrizeFromGil': date(2, 'spring', 17)})
        self.assertEqual(struct.unpack_from('<ii', f.parts['PFES'], 1), (1, 129))
        f, _ = farm()
        self.assertEqual(struct.unpack_from('<ii', f.parts['PFES'], 1), (-1, -1))

    def test_a_bag_of_a_mod(self):
        f, lost = farm(player={'items': join(thing(24) for _ in range(48))})
        self.assertEqual(lost, ['an item too many x12 (the bag)'])

    def test_co_op(self):
        """the other players and what is in their cabins"""
        cabin = building('Cabin', 20, 20, el('indoors', type='Cabin', name='Cabin', uniqueName='FarmHouse1', farmhandReference=88, objects=ground({(4, 4): craft('13', name='Furnace')})))
        big = building('Cabin', 30, 20, el('indoors', type='Cabin', name='Cabin', uniqueName='FarmHouse2', farmhandReference=99, objects=ground({(4, 4): craft('13', name='Furnace')})))
        hand = lambda n, i, up: el('Farmer', name=n, UniqueMultiplayerID=i, houseUpgradeLevel=up)
        f, lost = farm(farm={'buildings': join([cabin, big])}, farmhands=join([hand('Bob', 88, 0), hand('Cy', 99, 2), hand('', 5, 0)]))
        self.assertEqual(lost, ['the co-op player Bob', 'the co-op player Cy', 'the rooms of the cabin of Cy (the farm)'])
        self.assertEqual(len(f.objects()), 1)

    def test_too_many_marks_and_quests(self):
        quest = lambda i: el('Quest', id=i, questType=1, dailyQuest=False)
        f, lost = farm(player={'mailReceived': strings(*('m%d' % i for i in range(5000))), 'questLog': join(quest(T['quests'][i]) for i in range(45))})
        self.assertEqual(struct.unpack_from('<H', f.parts['PROG'])[0], 4096)
        self.assertTrue(any('marks of what was done' in l for l in lost))
        self.assertIn('a quest too many x5 (the journal)', lost)

    def test_letters_once(self):
        """a letter for tomorrow with its picture mark, and one in the box"""
        f, _ = farm(player={'mailbox': strings('Robin'), 'mailForTomorrow': strings('Lewis%&NL&%', 'Pam')})
        b = f.parts['MAIL']
        self.assertEqual((b[0], b[1], b[2:46].split(b'\0')[0], b[46:90].split(b'\0')[0], b[90], b[135]), (1, 2, b'Robin', b'Lewis', 1, 0))


    def test_a_statistic_twice(self):
        """with other capitals: they are added, as StatsDictionary does"""
        many = lambda *v: farm(player={'stats': {'Values': table(v)}})[0].parts['PROG']
        self.assertEqual(many(('giftsGiven', 5), ('GiftsGiven', 7)), many(('giftsGiven', 12)))
        self.assertNotEqual(many(('giftsGiven', 5)), many(('giftsGiven', 12)))

    def test_recipes(self):
        """a crafting recipe has its count beside it; a cooking recipe has nothing there, what was cooked is in another list"""
        dish = T['cooking'][0]
        f, _ = farm(player={'craftingRecipes': table([('Chest', 5), ('Torch', 0)]), 'cookingRecipes': table([(dish, 9)]), 'recipesCooked': table([(T['dish'][dish], 3)])})
        self.assertEqual(f.parts['CRFT'], b'\2\0' + b'\0\5Chest' + struct.pack('<I', 5) + b'\1' + bytes([len(dish)]) + dish.encode() + struct.pack('<I', 3))
        known = f.marks()
        for k in ('craft:Chest', 'craft:Torch', 'cook:' + dish): self.assertIn(C.cs_hash(k), known)

    def test_only_who_was_met(self):
        bond = lambda *names: table((n, el('Friendship', Points=250, Status='Friendly')) for n in names)
        f, lost = farm(player={'friendshipData': bond('Abigail', 'Leo', 'Nobody_Mod')})
        self.assertEqual((f.parts['FRND'][0], lost), (2, ['the friendship with Nobody_Mod']))

    def test_an_old_save_of_1_6(self):
        """what the original corrects when it loads a save from before 1.6.9 to 1.6.15 (SaveMigrator_1_6)"""
        letters = strings('museumCollectedRewardO_326_1', 'JunimoKart')
        old, new = (farm(player={'mailReceived': letters}, lastAppliedSaveFix=n)[0] for n in (80, 98))
        guide = C.cs_hash('HasDwarvishTranslationGuide')
        self.assertTrue(guide in old.marks() and guide not in new.marks())

    def test_where_the_farmer_wakes(self):
        bed = lambda i, x, y: el('BedFurniture', itemId=i, tileLocation=X('<X>%d</X><Y>%d</Y>' % (x, y)))
        wake = lambda house, **p: C.wake(ET.fromstring(save(player=p, house=house)).find('player'), {l.find('name').text: l for l in ET.fromstring(save(house=house)).find('locations')})
        room = {'furniture': join([bed('2076', 40, 4), bed('2052', 9, 8)])}                                # a child's, a double one
        house, spot_ = T['places']['FarmHouse'], X('<X>10</X><Y>9</Y>')
        self.assertEqual(wake(room, lastSleepLocation='FarmHouse', lastSleepPoint=spot_), (house, 9 * 16 + 8, 10 * 16, 1))
        tent = dict(lastSleepLocation='Tent', lastSleepPoint=X('<X>1</X><Y>1</Y>'))
        self.assertEqual(wake(room, houseUpgradeLevel=1, **tent), (house, 9 * 16 + 8, 10 * 16, 1))           # the farmer's own: a double one in a larger house
        self.assertEqual(wake(room, houseUpgradeLevel=0, **tent), (house, 3 * 16 + 8, 12 * 16, 0))           # there is no narrow one: at the door
        self.assertEqual(wake({}, houseUpgradeLevel=2), (house, 27 * 16 + 8, 31 * 16, 0))
        single = {'furniture': bed('2048', 9, 8)}
        self.assertEqual(wake(single, lastSleepLocation='FarmHouse', lastSleepPoint=spot_)[3], 1)
        self.assertEqual(wake({**single, 'objects': ground({(8, 9): chest('130', [])})}, lastSleepLocation='FarmHouse', lastSleepPoint=spot_), (house, 10 * 16 + 8, 10 * 16, 3))


class Things(unittest.TestCase):
    def held(self, xml, **a):
        from world import World
        lost = C.Lost()
        return World(lost).item(ET.fromstring('<a %s>%s</a>' % (S.XSI, xml))[0], 'x'), lost.lines()

    def test_a_flavoured_thing(self):
        """wine is one thing and what it was made of is another"""
        it, _ = self.held(thing('348', 2, preserve='Wine', preservedParentSheetIndex='398', price=240, quality=2))
        self.assertEqual((it.id, it.aux, it.aux2, it.count, it.quality), (OBJ['348'], OBJ['398'], 240, 2, 2))

    def test_wild_honey_and_plain_honey(self):
        self.assertEqual(self.held(thing('340', preserve='Honey', preservedParentSheetIndex='-1', price=100))[0].aux2, 100)
        self.assertEqual(self.held(thing('340', price=100))[0].aux2, 0)

    def test_the_same_number_twice(self):
        """(O)272 and (BC)272: a plant and a machine"""
        crop, machine = self.held(thing('272'))[0], self.held(thing('272', bigCraftable=True))[0]
        self.assertNotEqual(crop.kind, machine.kind)

    def test_two_rings_in_one(self):
        ring = lambda i: el('Ring', itemId=i)
        it, _ = self.held(thing('880', type='CombinedRing', combinedRings=join([ring('520'), ring('521')])))
        self.assertEqual((it.aux, it.aux2), (OBJ['520'], OBJ['521']))

    def test_a_name_for_a_number(self):
        """the things that are new in 1.6"""
        self.assertEqual(self.held(thing('Carrot', 3))[0].id, OBJ['Carrot'])
        root = farm(player={'items': thing('SummerSquash', 7)})
        self.assertEqual(root[1], [])

    def test_a_pan_on_the_head(self):
        """it is stored as a hat of its own name"""
        self.assertEqual(self.held(el('Item', type='Hat', itemId='SteelPanHat'))[0].id, T['items']['H']['SteelPanHat'])

    def test_a_trinket(self):
        """its strength comes from its seed"""
        frog = self.held(el('Item', type='Trinket', itemId='FrogEgg', generationSeed=77))[0]
        self.assertEqual(frog.id, T['items']['TR']['FrogEgg'])
        on, off = farm(player={'trinketItems': el('Item', type='Trinket', itemId='FrogEgg', generationSeed=77)})[0], farm()[0]
        self.assertNotEqual(on.parts['TRNK'], off.parts['TRNK'])

    def test_a_thing_of_a_mod(self):
        for x in (thing('Author.Mod_Cheese', name='Truffle Cheese'), thing('99999', name='Odd'), thing('Author.Sword', type='MeleeWeapon', name='Sword')):
            it, lost = self.held(x)
            self.assertIsNone(it)
            self.assertEqual(len(lost), 1)

    def test_empty_places(self):
        self.assertEqual(self.held(S.NONE), (None, []))


class Ground(unittest.TestCase):
    def test_a_chest(self):
        f, lost = farm(farm={'objects': ground({(60, 20): chest('130', [thing(24, 5), S.NONE, thing('Mod_X', name='X')], playerChoiceColor=dict(R=255, G=0, B=0))})})
        o = f.objects()[5, FARM, 60, 20]
        self.assertEqual((o['a'], o['b']), (0, 10))
        self.assertEqual(lost, ['X (Farm)'])

    def test_two_things_on_one_tile(self):
        f, lost = farm(farm={'objects': X(ground({(60, 20): craft('13', name='Furnace')}) + ground({(60, 20): craft('12', name='Keg')}))})
        self.assertEqual((len(f.objects()), lost), (1, ['Keg (Farm)']))

    def test_outside_the_map(self):
        f, lost = farm(farm={'objects': ground({(-3, 20): craft('13', name='Furnace'), (400, 2): craft('13', name='Furnace')})})
        self.assertEqual((len(f.objects()), lost), (0, ['Furnace x2 (Farm)']))

    def test_furniture_in_a_shed(self):
        """it is stored inside of the building, not with the places"""
        bench = el('Furniture', itemId='1120', tileLocation=X('<X>3</X><Y>5</Y>'))
        f, _ = farm(farm={'buildings': building('Shed', 20, 20, el('indoors', type='Shed', name='Shed', uniqueName='Shed1', furniture=bench))})
        self.assertEqual(struct.unpack_from('<H', f.parts['FURN'], 1)[0], 1)

    def test_a_place_of_a_mod(self):
        f, lost = farm(places=[place('Custom_Barnyard', objects=ground({(1, 1): craft('13'), (2, 1): craft('13')}))])
        self.assertEqual(lost, ['2 things (Custom_Barnyard)'])

    def test_too_many_animals(self):
        barn = building('Deluxe Barn', 20, 20, el('indoors', type='AnimalHouse', name='Deluxe Barn', uniqueName='B1', animals=herd((i, animal('Goat', i)) for i in range(520))))
        f, lost = farm(farm={'buildings': barn})
        self.assertEqual(len(lost), 8)

    def test_the_right_cellar(self):
        """each house has its own by a number; the farmer's can be another one than the first"""
        casks = lambda n: ground({(5 + i, 9): craft('163', 'Cask', name='Cask') for i in range(n)})
        f, lost = farm(places=[place('Cellar', 'Cellar', objects=casks(1)), place('Cellar2', 'Cellar', objects=casks(3))], cellarAssignments=table([(1, 88), (2, 77)], key='int', value='long'))
        self.assertEqual((len(f.objects()), {k[1] for k in f.objects()}, lost), (3, {T['places']['Cellar']}, []))

    def test_an_animal_without_days(self):
        """daysOwned is -1 until the first night of 1.6: the port asks for the age then, as the original does"""
        barn = building('Barn', 20, 20, el('indoors', type='AnimalHouse', name='Barn', uniqueName='B', animals=herd([(1, animal('Goat', 1, age=30, daysOwned=-1))])))
        f, _ = farm(farm={'buildings': barn})
        at = f.parts['ANML'].index(struct.pack('<hh', 30, -1))
        self.assertGreater(at, 0)

    def test_one_stump_in_two_lists(self):
        """an old save has the farm's stumps in both lists"""
        stump = el('ResourceClump', parentSheetIndex=600, width=2, height=2, health=10, tile=X('<X>50</X><Y>30</Y>'), netTile=X('<X>50</X><Y>30</Y>'))
        f, _ = farm(farm={'resourceClumps': join([stump, stump])})
        self.assertEqual(len(f.objects()), 1)

    def test_a_pond(self):
        pond = building('Fish Pond', 20, 20, fishType=128, currentOccupants=4, maxOccupants=5, lastUnlockedPopulationGate=5, neededItemCount=-1)
        b = farm(farm={'buildings': pond})[0].parts['POND']
        self.assertEqual((b[0], struct.unpack_from('<HBB', b, 2)), (1, (OBJ['128'], 4, 5)))

    def test_the_bird_with_a_gem(self):
        """which island place it is at today"""
        f, _ = farm(places=[place('IslandSouth'), place('IslandWest', locationGemBird=X('<tile />'))], currentGemBirdIndex=2)
        self.assertEqual(f.parts['IGEM'], bytes([2, 3]))
        self.assertEqual(farm()[0].parts['IGEM'], bytes([0, 0]))

    def test_mixed_bundles(self):
        """bundles in any order, and those of "remixed": nothing may count as finished by its place in the list"""
        key = sorted(T['bundles'], key=lambda k: int(k.rsplit('/', 1)[1]))
        data = table(((k, 'Name/O 1 1/%s/1' % T['bundles'][k]) for k in reversed(key)), value='string')
        plain, _ = farm(bundleData=data)
        same, _ = farm(bundleData=table(((k, 'Name/O 1 1/%s/1' % T['bundles'][k]) for k in key), value='string'))
        self.assertEqual(plain.parts['BNDL'], same.parts['BNDL'])

    def test_the_missing_bundle(self):
        """number 36 belongs to the theater, not to the Community Center: finished alone it opens neither"""
        marks = lambda *n: table(((36, X('<ArrayOfBoolean>%s</ArrayOfBoolean>' % ''.join('<boolean>%s</boolean>' % str(i in n).lower() for i in range(18)))),), key='int', value=None)
        center = lambda *n: farm(places=[place('CommunityCenter', 'CommunityCenter', bundles=marks(*n))])[0].parts['BNDL']
        none, some = center(), center(0, 1, 2)
        self.assertEqual([i for i in range(len(none)) if none[i] != some[i]], [none.index(bytes([36, 18])) + 2 + i for i in range(3)])
        self.assertEqual(some[-2:], bytes(2))


class Whole(unittest.TestCase):
    def test_damaged_numbers(self):
        """any text where a number should be, any field gone: a farm comes out or NotASave"""
        for bad in ('', ' ', '-1', '99999999999999999999', 'NaN', 'INF', 'abc', '3.5'):
            root = ET.fromstring(save(farm={'objects': ground({(60, 20): chest('130', [thing(24, 5)])})}))
            for e in root.iter():
                if not len(e) and e.text and e.text.lstrip('-').isdigit() and e.tag != 'whichFarm': e.text = bad
            C.convert(root)

    def test_the_overfull_farm(self):
        import time
        root = ET.fromstring(S.full())
        t = time.time()
        data, lost = C.convert(root)
        f = Farm(data)
        self.assertEqual(struct.unpack_from('<H', f.parts['WOBJ'])[0], 12000)
        self.assertTrue(any(l.startswith('furniture x') for l in lost.lines()))
        self.assertLess(time.time() - t, 60)

    def test_the_same_twice(self): self.assertEqual(C.convert(ET.fromstring(save()))[0], C.convert(ET.fromstring(save()))[0])


if __name__ == '__main__': unittest.main()
