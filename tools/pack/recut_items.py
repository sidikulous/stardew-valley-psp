#!/usr/bin/env python3
"""The sheets item icons, shops and tooltips draw from.
  Craftables, furniture_2/3, the *_furniture sheets, FreeCactuses, hats -> <name>.stx[i] as they are (icons.c)
  Portraits/<Name>.png -> port_<Name>.stx (64 px cells, 2 a row)
  tipicons (18 stat icons, then the health icon under the first), currency (coin, star, Qi coin... 9 px apart),
  portraitbg, clintmenu, scroll, buyback, clintswing (Clint's hammer, 5 frames 2 a row), trovebreak, mysterybreak
usage: recut_items.py [staging_dir] [assets_dir]   (missing inputs are skipped)"""
import sys
from pathlib import Path
from PIL import Image
from pack_texture import encode, pack_texture, picture

WHOLE = ['LooseSprites/Cursors_1_6', 'Characters/Crow', 'TerrainFeatures/hoeDirtDark', 'LooseSprites/terraria_cat', 'LooseSprites/SeaMonster', 'LooseSprites/parrots', 'LooseSprites/birds', 'LooseSprites/SuspensionBridge', 'LooseSprites/SandDuggy', 'LooseSprites/ParrotPlatform', 'LooseSprites/GemBird',
         'LooseSprites/Cloudy_Ocean_BG', 'LooseSprites/Cloudy_Ocean_BG_Night', 'LooseSprites/LightRays', 'LooseSprites/ForgeMenu', 'LooseSprites/FieldOfficeDonationMenu', 'TileSheets/Craftables', 'TileSheets/furniture_2', 'TileSheets/furniture_3', 'TileSheets/joja_furniture', 'TileSheets/junimo_furniture',
         'TileSheets/retro_furniture', 'TileSheets/wizard_furniture', 'TileSheets/FreeCactuses', 'TileSheets/ChairTiles', 'Characters/Farmer/hats',
         *(f'TileSheets/{n}Front' for n in ('furniture', 'furniture_2', 'furniture_3', 'joja_furniture', 'junimo_furniture', 'retro_furniture', 'wizard_furniture'))]   # drawn over whoever sits


def prairie_sheet(stg, out, written):
    """prairie.stx: Cursors (128, 1648, 512, 176), the art of Journey of the Prairie King, its card of keys redrawn for the PSP's buttons"""
    im = Image.open(stg / 'textures/Cursors.png').convert('RGBA').crop((128, 1648, 640, 1824))
    im.paste((0, 0, 0, 0), (0, 0, 112, 56))                 # a corner of something else
    X, ink, cap = 224, im.getpixel((224, 0)), im.getpixel((224 + 16, 4))
    im.paste(im.crop((X + 46, 3, X + 74, 23)), (X + 6, 3))  # the arrows, on the side that moves
    for x, y, sign in ((56, 4, 'triangle'), (47, 13, 'square'), (56, 13, 'cross'), (65, 13, 'circle')):
        im.paste(cap, (X + x, y, X + x + 8, y + 8))
        for j, row in enumerate(PAD[sign]):
            for i, c in enumerate(row):
                if c == '#':
                    im.putpixel((X + x + 1 + i, y + 1 + j), ink)
    im.paste(cap, (X + 16, 34, X + 43, 41))
    for i, rows in enumerate((('#..', '#..', '#..', '#..', '###'), ('..#', '..#', '.#.', '#..', '#..'), ('##.', '#.#', '##.', '#.#', '#.#'))):   # L/R
        for j, row in enumerate(rows):
            for k, c in enumerate(row):
                if c == '#':
                    im.putpixel((X + 24 + i * 4 + k, 35 + j), ink)
    (out / 'prairie.stx').write_bytes(encode(im)[0])
    written.append(out / 'prairie.stx')


def psp_button(im, x, y, sign, size=6):
    """the pad's sign over a button of a ControllerMaps picture cut to half size: x y = the button's centre"""
    for j, row in enumerate(PAD[sign]):
        for i, c in enumerate(row):
            if c == '#':
                im.putpixel((x - len(row) // 2 + i, y - len(PAD[sign]) // 2 + j), SIGN[sign])


SIGN = {'cross': (120, 178, 240, 255), 'square': (238, 130, 214, 255), 'circle': (255, 100, 90, 255), 'triangle': (64, 226, 160, 255)}


def blank_button(im, box):
    """a button's own letter (bright, not grey) becomes the button's grey"""
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            r, g, b, a = im.getpixel((x, y))
            if a and (max(r, g, b) - min(r, g, b) > 60 or min(r, g, b) > 130):
                im.putpixel((x, y), (80, 80, 80, 255))


def button_at(im, box, bright):
    """the middle of the button in box: its letter is the only thing there in a colour bright() takes (the words over it move it, by language)"""
    at = [(x, y) for y in range(box[1], box[3]) for x in range(box[0], box[2]) if bright(im.getpixel((x, y)))]
    xs, ys = [p[0] for p in at], [p[1] for p in at]
    return (min(xs) + max(xs) + 1) // 2, (min(ys) + max(ys) + 1) // 2


def select_pill(im, x, y):
    """the SELECT button, 27x11"""
    word = ('### ### #   ### ### ###', '#   #   #   #   #    # ', '### ##  #   ##  #    # ', '  # #   #   #   #    # ', '### ### ### ### ###  # ')
    for j in range(11):
        for i in range(27):
            if not (i in (0, 26) and j in (0, 10)):
                im.putpixel((x + i, y + j), (22, 22, 22, 255) if i in (0, 26) or j in (0, 10) else (80, 80, 80, 255))
    for j, row in enumerate(word):
        for i, c in enumerate(row):
            if c == '#':
                im.putpixel((x + 2 + i, y + 3 + j), (190, 190, 190, 255))


def guide_sheet(stg, out, written):
    """guide.stx: ControllerMaps (512, 0, 168, 152), ButtonTutorialMenu's two cards at the size they are drawn, with the PSP's buttons"""
    p = stg / 'art/LooseSprites/ControllerMaps.png'
    im = Image.open(p).convert('RGBA').crop((512, 0, 680, 152))
    at = (button_at(im, (12, 90, 64, 134), lambda c: c[1] > 200 and c[0] < 160 and c[2] < 80), 'cross'), \
        (button_at(im, (96, 26, 148, 86), lambda c: c[2] > 200 and c[1] > 180 and c[0] < 60), 'square'), \
        (button_at(im, (96, 98, 148, 134), lambda c: c[0] == c[1] == c[2] and c[0] > 130), 'circle')
    for (x, y), _ in at:
        blank_button(im, (x - 11, y - 11, x + 12, y + 12))
    im = im.resize((84, 76), Image.BOX)
    for (x, y), sign in at:
        psp_button(im, x // 2, y // 2, sign)
    (out / 'guide.stx').write_bytes(encode(im)[0])
    written.append(out / 'guide.stx')


def title_sheets(stg, out, written, cut):
    """the title screen (title.c), whose pictures are drawn at 3 of 1440 x 816: one pixel here. The logo is drawn at 2 there: two thirds"""
    cur, c2, tb, cl = 'textures/Cursors.png', 'art/LooseSprites/Cursors2.png', 'art/Minigames/TitleButtons.png', 'art/Minigames/Clouds.png'
    cut('titlehills.stx', (512, 296), (cur, (0, 886, 512, 1034), (0, 0)), (cur, (0, 737, 512, 885), (0, 148)))
    cut('titleclouds.stx', (512, 490), (cl, (0, 0, 512, 337), (0, 0)), (cl, (0, 554, 165, 696), (0, 337)), (cl, (390, 543, 512, 696), (165, 337)),
        (cl, (152, 447, 275, 502), (288, 337)), (cl, (0, 471, 149, 537), (288, 393)), (cl, (410, 467, 473, 504), (440, 393)))
    cut('titlebits.stx', (512, 410), (tb, (0, 300, 400, 655), (0, 0)), (tb, (296, 227, 400, 248), (400, 0)), ('art/LooseSprites/parrots.png', (120, 0, 192, 96), (400, 24)),
        (cur, (355, 1183, 531, 1232), (0, 356)), (cur, (280, 1954, 296, 1962), (180, 356)), ('art/TileSheets/critters.png', (128, 96, 320, 128), (200, 356)),
        (c2, (224, 148, 256, 169), (400, 124)), (cur, (646, 895, 701, 943), (436, 124)), (c2, (131, 196, 140, 206), (496, 124)), (cur, (128, 384, 146, 393), (400, 176)),
        (cur, (0, 16, 16, 32), (420, 176)), (cur, (540, 333, 592, 346), (400, 200)), (cur, (592, 333, 644, 346), (400, 216)), (cur, (473, 36, 497, 60), (456, 200)))
    cut('yellowletters.stx', (228, 104), ('art/LooseSprites/yellowLettersLogo.png', (0, 0, 228, 104), (0, 0)))
    c = Image.open(stg / cur).convert('RGBA')
    sky = Image.new('RGBA', (512, 264))
    sky.paste(c.crop((0, 1453, 369, 1648)).resize((492, 260), Image.NEAREST), (0, 0))   # the stars, drawn at 4
    for x, at in ((703, 496), (702, 504)):
        sky.paste(c.crop((x, 1912, x + 1, 2176)).resize((8, 264), Image.NEAREST), (at, 0))
    t = Image.open(stg / tb).convert('RGBA')
    im = Image.new('RGBA', (512, 208))
    third = lambda p: p.resize((p.width * 2 // 3, p.height * 2 // 3), Image.LANCZOS)

    def moved(src, step, n, at, box, to):   # what moves on the logo, laid on it in the logo's own pixels, box = the part to redraw
        for i in range(n):
            logo = Image.new('RGBA', (402, 189))
            logo.paste(t.crop((0, 0, 400, 187)), (0, 0))
            logo.alpha_composite(t.crop((src[0] + i * step, src[1], src[0] + i * step + step, src[1] + src[2])), at)
            p = third(logo.crop(box))
            im.paste(p, (to[0] + i * p.width, to[1]))
    logo = Image.new('RGBA', (402, 189))
    logo.paste(t.crop((0, 0, 400, 187)), (0, 0))
    im.paste(third(logo), (0, 0))
    im.paste(t.crop((0, 187, 148, 303)), (276, 0))
    im.paste(t.crop((222, 187, 296, 303)), (424, 0))
    im.paste(t.crop((296, 252, 362, 306)), (0, 128))
    moved((0, 491, 68), 42, 9, (251, 26), (249, 24, 294, 96), (70, 128))      # the door in the E
    moved((296, 187, 21), 27, 3, (327, 107), (327, 105, 354, 129), (70, 180))   # leaves in the wind
    moved((296, 208, 18), 22, 3, (16, 16), (15, 15, 39, 36), (130, 180))
    for name, i in (('titlesky', sky), ('titlelogo', im)):
        (out / f'{name}.stx').write_bytes(encode(i)[0])
        written.append(out / f'{name}.stx')


PAD = {'triangle': ('..##..', '..##..', '.#..#.', '.#..#.', '#....#', '######'), 'square': ('######', '#....#', '#....#', '#....#', '#....#', '######'),
       'cross': ('#....#', '.#..#.', '..##..', '..##..', '.#..#.', '#....#'), 'circle': ('.####.', '#....#', '#....#', '#....#', '#....#', '.####.')}


def boat_sheets(cut):
    """Willy's boat (boat.c), and the way over (boatjourney.c): each 790 x 849 map in three pieces no wider than a texture"""
    cut('jelly.stx', (96, 32), ('maptex/Festivals.png', (256, 16, 352, 48), (0, 0)))   # IslandLocation.addMoonlightJellies
    cut('willysboat.stx', (384, 381), ('art/LooseSprites/WillysBoat.png', (0, 0, 384, 381), (0, 0)))
    for z in ('spring', 'summer', 'fall', 'winter'):
        m = f'art/Minigames/{z}_boatJourneyMap.png'
        cut(f'boatmap_{z}_a.stx', (512, 512), (m, (0, 0, 512, 512), (0, 0)))
        cut(f'boatmap_{z}_b.stx', (512, 512), (m, (512, 0, 640, 512), (0, 0)), (m, (640, 0, 790, 500), (128, 0)), (m, (640, 500, 790, 574), (278, 0)),
            (m, (512, 512, 640, 849), (278, 80)))
        cut(f'boatmap_{z}_c.stx', (512, 337), (m, (0, 512, 512, 849), (0, 0)))


def recut_items(stg, out):
    stg, out = Path(stg), Path(out)
    written = []

    def cut(name, size, *parts):   # parts: (sheet, box, at)
        im = Image.new('RGBA', size)
        for sheet, box, at in parts:
            piece = picture(stg / sheet).crop(box)
            assert piece.getbbox(), f'{name}: {sheet} {box} is empty'
            im.paste(piece, at)
        (out / name).write_bytes(encode(im)[0])
        written.append(out / name)

    for s in WHOLE:
        written.extend(pack_texture(stg / f'art/{s}.png', out, None))
    for p in sorted((stg / 'art/Portraits').glob('*.png')):
        im = picture(p)
        cut(f'port_{p.stem}.stx', im.size, (f'art/Portraits/{p.name}', (0, 0, *im.size), (0, 0)))
    t1 = 'art/LooseSprites/temporary_sprites_1.png'
    cur, c2, c16 = 'textures/Cursors.png', 'art/LooseSprites/Cursors2.png', 'art/LooseSprites/Cursors_1_6.png'
    ft = 'art/TileSheets/fruitTrees.png'
    for r in (0, 1, 2, 3, 4, 5, 7, 8):   # Data/FruitTrees TextureSpriteRow
        cut(f'fruittree{r}.stx', (432, 80), (ft, (0, r * 80, 432, r * 80 + 80), (0, 0)))
    cut('fruitleaf.stx', (32, 72), *((ft, (384 + s * 16, r * 80, 392 + s * 16, r * 80 + 8), (s * 8, r * 8)) for r in (0, 1, 2, 3, 4, 5, 7, 8) for s in range(3)))
    cut('giantcrops.stx', (96, 64), (c16, (320, 448, 416, 512), (0, 0)))   # Powdermelon, Qi Fruit
    prairie_sheet(stg, out, written)
    guide_sheet(stg, out, written)
    boat_sheets(cut)
    # water.c: drawn at 1, so 4 px a dot
    w = Image.open(stg / 'textures/Cursors.png').convert('RGBA').crop((0, 2064, 640, 2320)).resize((160, 64), Image.Resampling.NEAREST)
    (out / 'water.stx').write_bytes(encode(w)[0])
    written.append(out / 'water.stx')
    cut('hudbox.stx', (168, 80), *((cur, (x, y, x + w, y + h), at) for x, y, w, h, at in (   # DayTimeMoneyBox, MoneyDial, drawHUD
        (333, 431, 71, 43, (0, 0)), (340, 472, 65, 17, (0, 44)), (317, 421, 96, 8, (0, 62)), (406, 441, 12, 32, (72, 0)), (324, 477, 7, 19, (85, 0)),
        (286, 430, 5, 80, (120, 0)), (383, 493, 11, 14, (99, 0)), (395, 497, 3, 8, (111, 0)), (128, 208, 32, 16, (85, 20)), (191, 406, 12, 11, (85, 37)),
        (412, 495, 5, 4, (99, 15)), (356, 449, 1, 1, (117, 0)), (366, 412, 5, 6, (105, 37)))),
        *((c16, (x, y, x + w, y + h), at) for x, y, w, h, at in ((243, 293, 12, 8, (96, 62)), (257, 228, 39, 18, (126, 0)), (298, 237, 12, 12, (126, 19)),
        (297, 229, 9, 8, (139, 19)), (241, 503, 9, 9, (149, 19)), (251, 506, 5, 5, (159, 19)))))
    im = Image.open(stg / 'art/LooseSprites/EmoteMenu.png').convert('RGBA')
    select_pill(im, 104, 20)                 # SELECT, the ring's hint, in its empty corner
    (out / 'emotemenu.stx').write_bytes(encode(im)[0])
    written.append(out / 'emotemenu.stx')
    cut('ghtile.stx', (16, 16), (cur, (669, 1957, 685, 1973), (0, 0)))
    cut('smokepuff.stx', (10, 10), (cur, (372, 1956, 382, 1966), (0, 0)))
    cut('bolt.stx', (37, 57), (cur, (644, 1078, 681, 1135), (0, 0)))
    cut('tipicons.stx', (180, 20), (cur, (0, 428, 180, 448), (0, 0)))
    cut('currency.stx', (45, 10), (cur, (193, 373, 238, 383), (0, 0)))
    cut('portraitbg.stx', (74, 74), (cur, (603, 414, 677, 488), (0, 0)))
    cut('clintmenu.stx', (140, 78), (cur, (0, 512, 140, 590), (0, 0)))
    bb = 'art/LooseSprites/Billboard.png'
    cut('questui.stx', (105, 54), (cur, (384, 373, 402, 391), (0, 0)), (cur, (384, 396, 399, 411), (18, 0)), (cur, (403, 373, 412, 382), (33, 0)),
        (cur, (379, 357, 382, 360), (42, 0)), (cur, (410, 501, 419, 510), (45, 0)), (cur, (395, 497, 398, 505), (54, 0)), (cur, (412, 495, 417, 499), (57, 0)),
        (cur, (317, 410, 340, 419), (0, 18)), (cur, (341, 410, 364, 419), (23, 18)), (cur, (322, 498, 334, 510), (46, 18)), (cur, (293, 360, 317, 384), (0, 30)),
        (cur, (280, 410, 296, 426), (24, 30)), (cur, (346, 392, 354, 400), (40, 30)), (c16, (103, 2, 113, 13), (48, 30)), (c16, (71, 63, 79, 78), (58, 30)),
        (c2, (112, 32, 128, 46), (66, 30)), (cur, (403, 496, 408, 510), (100, 0)))
    # the TV: one programme a row (42x28 frames), then the 13x13 overlays (tv.c has the same order)
    cut('tv.stx', (126, 224), (cur, (413, 305, 497, 333), (0, 0)), (cur, (497, 305, 539, 333), (84, 0)), (cur, (540, 305, 624, 333), (0, 28)), (cur, (624, 305, 666, 333), (84, 28)),
        (cur, (517, 361, 601, 389), (0, 56)), (c16, (424, 447, 466, 475), (84, 56)), (cur, (602, 361, 686, 389), (0, 84)), (c16, (424, 476, 466, 504), (84, 84)),
        (c2, (172, 33, 256, 61), (0, 112)), (c2, (148, 62, 190, 90), (84, 112)), (c16, (386, 334, 512, 362), (0, 140)), (c16, (213, 335, 256, 363), (0, 168)),
        *((cur, (x, y, x + 52, y + 13), at) for x, y, at in ((413, 333, (43, 168)), (413, 346, (43, 181)), (413, 359, (0, 196)), (413, 372, (52, 196)), (465, 333, (0, 209)), (465, 346, (52, 209)))))
    cut('tvsigns.stx', (104, 65), *((cur, (x, y, x + 52, y + 13), at) for x, y, at in ((540, 333, (0, 0)), (592, 333, (52, 0)), (644, 333, (0, 13)), (540, 346, (52, 13)), (592, 346, (0, 26)),
        (465, 359, (52, 26)))), (c16, (178, 363, 256, 376), (0, 39)))
    # Wallpaper.drawInMenu: the roll's box (16 px) with the pattern over it at half size; walls, MoreWalls, floors, MoreFloors
    maps = [stg / f'maptex/{n}.png' for n in ('walls_and_floors', 'wallpapers_2', 'floors_2')]
    box, (old, walls, floors) = Image.open(stg / c2).convert('RGBA'), (Image.open(p).convert('RGBA') for p in maps)
    cells = [(old, i, 0, 0) for i in range(112)] + [(walls, i, 0, 0) for i in range(26)] + [(old, i, 1, 336) for i in range(88)] + [(floors, i, 1, 0) for i in range(9)]
    im = Image.new('RGBA', (256, 240))
    for k, (src, i, floor, top) in enumerate(cells):
        cell = box.crop((55, 31, 71, 47) if floor else (39, 31, 55, 47))
        x, y, w, h = (i % 8 * 32, top + i // 8 * 32, 28, 26) if floor else (i % 16 * 16, i // 16 * 48 + 8, 16, 28)
        pic = src.crop((x, y, x + w, y + h)).resize((w // 2, h // 2), Image.Resampling.BOX)
        cell.alpha_composite(pic, (8 - w // 4, 8 - h // 4 - floor))
        im.paste(cell, (k % 16 * 16, k // 16 * 16))
    (out / 'papericons.stx').write_bytes(encode(im)[0])
    written.append(out / 'papericons.stx')
    # MenuTiles 40 boots, 41 ring, 42 hat, 69 shirt, 68 trousers, 57 a slot the bag doesn't have yet
    cut('equipslots.stx', (448, 64), *(('textures/MenuTiles.png', (t % 4 * 64, t // 4 * 64, t % 4 * 64 + 64, t // 4 * 64 + 64), (i * 64, 0)) for i, t in enumerate((40, 41, 42, 69, 68, 57, 70))))
    # Clothing.drawInMenu: the shirts' front 8x8, 16 a row, their dyed layer 128 to the right; then the trousers' own icons (icons.c)
    fa = 'art/Characters/Farmer/'
    shirts, pants = (Image.open(stg / fa / f'{n}.png').convert('RGBA') for n in ('shirts', 'pants'))
    rows = shirts.height // 32
    assert rows == 19 and pants.width == 1920
    im = Image.new('RGBA', (256, rows * 8 + 16))
    for r in range(rows):
        im.paste(shirts.crop((0, r * 32, 256, r * 32 + 8)), (0, r * 8))
    for i in range(16):
        x, y = i % 10 * 192, i // 10 * 688 + 672
        im.paste(pants.crop((x, y, x + 16, y + 16)), (i * 16, rows * 8))
    (out / 'clothicons.stx').write_bytes(encode(im)[0])
    written.append(out / 'clothicons.stx')
    cut('fridge.stx', (16, 32), (c2, (0, 192, 16, 224), (0, 0)))   # FarmHouse.drawAboveFrontLayer: its door open
    cut('board.stx', (338, 198), (bb, (0, 0, 338, 198), (0, 0)))
    cut('calendar.stx', (301, 198), (bb, (0, 198, 301, 396), (0, 0)))
    cut('boardbits.stx', (94, 66), (bb, (1, 398, 85, 410), (0, 0)), (bb, (140, 397, 150, 408), (84, 0)), (bb, (0, 427, 39, 481), (0, 12)))
    cut('scroll.stx', (20, 25), (cur, (421, 459, 441, 484), (0, 0)))
    cut('shoptabs.stx', (96, 48), *((c2, (x, y, x + 16, y + 16), (i * 16, 0)) for i, (x, y) in enumerate(((96, 48), (48, 64), (32, 64)))),
        *((c2, (x, y, x + 16, y + 16), (i * 16, 16)) for i, (x, y) in enumerate(((96, 48), (80, 48), (64, 48), (64, 64), (96, 64), (80, 64)))),
        *((c2, (x, y, x + 16, y + 16), (i * 16, 32)) for i, (x, y) in enumerate(((0, 48), (16, 48), (32, 48), (48, 48), (0, 64), (16, 64)))))
    # character creation (menu_create.c): the portrait's backdrop, then the pieces in its order
    cut('nightbg.stx', (128, 192), ('art/LooseSprites/nightbg.png', (0, 0, 128, 192), (0, 0)))
    cut('createbg.stx', (128, 192), ('art/LooseSprites/daybg.png', (0, 0, 128, 192), (0, 0)))
    cut('create.stx', (256, 120), (cur, (128, 192, 160, 208), (0, 0)), (cur, (381, 361, 391, 371), (32, 0)), (cur, (227, 425, 245, 434), (42, 0)), (c2, (154, 154, 174, 174), (60, 0)),
        *((cur, (160 + i * 16, 208, 176 + i * 16, 224), (80 + i * 16, 0)) for i in range(6)), (c16, (256, 381, 288, 397), (176, 0)), (c16, (256, 365, 288, 381), (208, 0)),
        (cur, (0, 324, 22, 344), (0, 20)), *((cur, (x, y, x + 22, y + 20), (64 + i * 22, 20)) for i, (x, y) in enumerate(((22, 324), (44, 324), (66, 324), (88, 324), (0, 345), (22, 345)))),
        ('art/LooseSprites/farm_ranching_icon.png', (0, 0, 22, 20), (196, 20)), (cur, (375, 357, 378, 360), (22, 20)), (cur, (64, 256, 96, 288), (32, 20)),
*((cur, (x, y, x + 64, y + 64), (i * 64, 56)) for i, (x, y) in enumerate(((0, 256), (0, 192), (128, 256), (64, 192)))))   # tiles 44, 33, 46, 34
    # the opening (intro.c). No piece may cross a 512 px page, so the big pictures are cut up.
    jo, mi = 'art/Minigames/jojacorps.png', 'art/Minigames/Intro.png'
    cut('gproom.stx', (427, 480), (jo, (427, 0, 854, 480), (0, 0)))
    cut('gpoffice.stx', (427, 240), (jo, (0, 0, 427, 240), (0, 0)))
    cut('gpdesk.stx', (427, 180), (jo, (0, 240, 427, 420), (0, 0)))
    for i in range(3):
        cut(f'gpstrip{i}.stx', (400, 180), (jo, (i * 400, 600, i * 400 + 400, 780), (0, 0)))
    cut('gpbits.stx', (512, 352), (jo, (264, 434, 427, 575), (0, 0)), (jo, (20, 428, 252, 600), (164, 0)), (jo, (895, 735, 924, 771), (420, 0)), (jo, (729, 508, 1122, 587), (0, 172)),
        (jo, (550, 540, 713, 575), (0, 252)), (jo, (427, 480, 723, 522), (0, 288)), (jo, (427, 522, 537, 573), (300, 288)), (jo, (264, 581, 486, 599), (0, 332)))
    cut('intro.stx', (240, 357), (mi, (0, 0, 240, 357), (0, 0)))
    cut('introtrees.stx', (256, 64), ('art/Minigames/treestrip.png', (0, 0, 256, 64), (0, 0)))
    cut('introhills.stx', (320, 296), (cur, (0, 886, 320, 1034), (0, 0)), (cur, (320, 886, 639, 1034), (0, 148)))
    cut('introvalley.stx', (320, 240), (cur, (0, 737, 320, 857), (0, 0)), (cur, (320, 737, 639, 857), (0, 120)))
    so = 'maptex/spring_outdoorsTileSheet.png'
    cut('introroad.stx', (144, 96), (so, (48, 0, 96, 96), (0, 0)), (so, (0, 0, 48, 64), (48, 0)), (so, (16, 64, 32, 96), (48, 64)), (so, (112, 144, 128, 160), (96, 0)),
        (so, (112, 160, 128, 176), (96, 16)), (so, (144, 256, 160, 288), (112, 0)), (so, (128, 224, 176, 256), (96, 32)))
    # the bus's hub (21,54,5,5), sixteen steps of a clockwise turn
    hub, im = Image.new('RGBA', (7, 7)), Image.new('RGBA', (112, 7))
    hub.paste(Image.open(stg / mi).convert('RGBA').crop((21, 54, 26, 59)), (1, 1))
    for i in range(16):
        im.paste(hub.rotate(-22.5 * i), (i * 7, 0))
    (out / 'introwheel.stx').write_bytes(encode(im)[0])
    written.append(out / 'introwheel.stx')
    title_sheets(stg, out, written, cut)
    cut('textbox.stx', (192, 48), ('art/LooseSprites/textBox.png', (0, 0, 192, 48), (0, 0)))
    cut('keyboard.stx', (80, 48), (c2, (0, 144, 80, 192), (0, 0)))
    cut('buyback.stx', (16, 16), (c2, (64, 240, 80, 256), (0, 0)))
    cut('clintswing.stx', (64, 144), ('art/Characters/Clint.png', (0, 192, 64, 336), (0, 0)))
    cut('trovebreak.stx', (108, 21), ('art/LooseSprites/temporary_sprites_1.png', (388, 123, 496, 144), (0, 0)))
    cut('mysterybreak.stx', (192, 58), (c16, (0, 27, 192, 51), (0, 0)), (c16, (256, 27, 448, 51), (0, 24)),
        (cur, (372, 1956, 382, 1966), (0, 48)), (c16, (0, 52, 30, 57), (10, 48)), ('art/LooseSprites/temporary_sprites_1.png', (499, 132, 504, 137), (40, 48)))
    buf = 'art/TileSheets/BuffsIcons.png'   # one icon per skill, in Farmer's order (LevelUpMenu.sourceRectForLevelIcon)
    cut('levelup.stx', (96, 118), (cur, (363, 87, 421, 109), (0, 0)), (cur, (364, 79, 399, 84), (58, 0)), (cur, (0, 624, 96, 704), (0, 38)),
        *((buf, (x, y, x + 16, y + 16), (i * 16, 22)) for i, (x, y) in enumerate(((0, 0), (16, 0), (80, 0), (32, 0), (128, 16)))))
    cut('lightglow.stx', (41, 67), (cur, (21, 1695, 62, 1762), (0, 0)))
    cut('snowprint.stx', (6, 6), (cur, (247, 407, 253, 413), (0, 0)))
    cut('flame.stx', (48, 11), (cur, (276, 1985, 324, 1996), (0, 0)))
    # the bus, six door frames, Pam at the wheel, the windscreen over the farmer (Desert.cs)
    cut('bus.stx', (133, 105), (cur, (288, 1247, 416, 1311), (0, 0)), (cur, (288, 1311, 384, 1349), (0, 64)), (cur, (384, 1311, 399, 1330), (96, 64)),
        (c2, (0, 0, 21, 41), (112, 64)))
    cut('sc_forest.stx', (246, 153),
        (cur, (142, 1382, 251, 1452), (137, 0)), (cur, (112, 1424, 142, 1448), (65, 117)), (cur, (142, 1424, 158, 1427), (0, 150)),
        (cur, (71, 1966, 89, 1984), (110, 117)), (cur, (167, 1966, 185, 1984), (129, 117)), (cur, (600, 1957, 664, 1989), (0, 117)),
        (cur, (99, 1423, 112, 1442), (96, 117)), (cur, (51, 1444, 56, 1449), (229, 117)), (cur, (89, 1445, 107, 1448), (17, 150)),
        (cur, (57, 1430, 97, 1442), (148, 117)), (cur, (225, 1388, 232, 1393), (235, 117)), (c16, (213, 472, 233, 481), (208, 117)),
        (c16, (235, 472, 253, 484), (189, 117)), (c16, (257, 108, 393, 224), (0, 0)))
    cut('sc_mountain.stx', (178, 129),
        (cur, (439, 1385, 517, 1433), (0, 81)), (cur, (640, 2176, 704, 2256), (0, 0)), (cur, (640, 1453, 704, 1533), (65, 0)),
        (cur, (646, 1218, 694, 1298), (130, 0)), (cur, (288, 1349, 364, 1377), (79, 81)), (cur, (335, 1410, 356, 1431), (156, 81)))
    cut('sc_desert.stx', (208, 178),
        (t1, (0, 513, 208, 614), (0, 0)), (t1, (0, 614, 160, 640), (0, 152)), (t1, (208, 591, 273, 640), (0, 102)),
        (t1, (181, 633, 188, 639), (161, 152)))
    cut('sc_books.stx', (201, 203),
        (c16, (0, 433, 110, 512), (85, 0)), (cur, (0, 1183, 84, 1343), (0, 0)), (c16, (258, 335, 284, 364), (0, 161)),
        (c16, (89, 446, 133, 453), (45, 161)), (c16, (110, 488, 127, 512), (27, 161)), (c16, (127, 508, 195, 512), (0, 199)),
        (c16, (110, 474, 210, 481), (90, 161)), (c16, (110, 467, 210, 474), (0, 191)), (c16, (110, 481, 210, 488), (101, 191)))
    cut('sc_joja.stx', (174, 128),
        (cur, (424, 1275, 598, 1325), (0, 52)), (cur, (424, 1325, 598, 1376), (0, 0)), (cur, (66, 1678, 240, 1703), (0, 103)))
    cut('sc_town.stx', (119, 97),
        (cur, (369, 399, 374, 408), (22, 81)), (cur, (363, 395, 368, 408), (16, 81)), (cur, (375, 404, 379, 408), (28, 81)),
        (cur, (302, 1946, 317, 1962), (0, 81)), (cur, (304, 256, 324, 274), (78, 0)), (cur, (643, 1305, 663, 1323), (99, 0)),
        (c16, (256, 432, 320, 512), (0, 0)), (cur, (348, 1916, 360, 1936), (65, 0)))
    cut('sc_marks.stx', (85, 92),
        (cur, (141, 465, 161, 489), (65, 32)), (cur, (175, 425, 187, 437), (34, 58)), (cur, (395, 497, 398, 505), (82, 75)),
        (c16, (240, 240, 256, 256), (0, 58)), (cur, (372, 1956, 382, 1966), (71, 75)), (t1, (448, 546, 512, 571), (0, 32)),
        (c16, (495, 412, 511, 428), (17, 58)), (cur, (346, 1971, 366, 1976), (0, 87)), (cur, (576, 271, 660, 302), (0, 0)),
        (cur, (0, 499, 70, 510), (0, 75)))
    cut('sasquatch.stx', (256, 96), ('art/Characters/asldkfjsquaskutanfsldk.png', (0, 0, 256, 96), (0, 0)))
    cut('rummage.stx', (84, 40), (c2, (22, 0, 90, 36), (0, 0)), (cur, (372, 1956, 382, 1966), (68, 0)), (cur, (144, 447, 159, 462), (68, 10)),
        (cur, (598, 1275, 611, 1279), (0, 36)))
    # with the OK and Cancel tiles (Cursors 46, 47) at the size they are drawn
    big, im = Image.open(stg / cur).convert('RGBA'), Image.new('RGBA', (64, 28))
    for box, at in (((322, 498, 334, 510), (0, 0)), ((595, 1748, 604, 1759), (12, 0)), ((193, 373, 202, 382), (21, 0)), ((421, 459, 432, 471), (30, 0)),
                    ((421, 472, 432, 484), (41, 0)), ((403, 383, 409, 389), (52, 0)), ((435, 463, 441, 473), (58, 0))):
        im.paste(big.crop(box), at)
    for i in (0, 1):
        im.paste(big.crop((128 + 64 * i, 256, 192 + 64 * i, 320)).resize((16, 16), Image.Resampling.NEAREST), (16 * i, 12))
    (out / 'loadui.stx').write_bytes(encode(im)[0])
    written.append(out / 'loadui.stx')
    cut('cutstars.stx', (320, 376), (cur, (0, 1454, 320, 1642), (0, 0)), (cur, (320, 1454, 639, 1642), (0, 188)))   # cutgames.c
    cut('boardgame.stx', (138, 74), ('art/LooseSprites/boardGameBorder.png', (0, 0, 138, 74), (0, 0)))
    for name, src in (('marucomet', 'Minigames/MaruComet'), ('cowphotos', 'LooseSprites/cowPhotos'), ('cowphotosw', 'LooseSprites/cowPhotosWinter'), ('boardslides', 'LooseSprites/boardGame')):
        p = stg / f'art/{src}.png'
        size = Image.open(p).size
        cut(f'{name}.stx', size, (f'art/{src}.png', (0, 0, *size), (0, 0)))
    da = stg / 'art/Minigames/Darts.png'   # darts.c: the board at 0.8 (as large as it gets on 272 lines), the aim, three frames of a dart, one left over
    src, im = Image.open(da).convert('RGBA'), Image.new('RGBA', (256, 320))
    im.paste(src.crop((0, 0, 320, 320)).resize((256, 256), Image.Resampling.BOX), (0, 0))
    im.paste(src.crop((0, 320, 64, 384)), (0, 256))
    im.paste(src.crop((0, 384, 48, 416)), (64, 256))
    im.paste(src.crop((64, 384, 80, 416)), (112, 256))
    (out / 'darts.stx').write_bytes(encode(im)[0])
    written.append(out / 'darts.stx')
    cut('achieve.stx', (16, 16), (cur, (294, 392, 310, 408), (0, 0)))
    im = Image.open(stg / cur).convert('RGBA').crop((448, 128, 512, 192)).resize((16, 16), Image.Resampling.NEAREST)   # Cursors tile 29
    (out / 'freetile.stx').write_bytes(encode(im)[0])
    written.append(out / 'freetile.stx')
    # showSwordSwipe's two arcs, then one white pixel
    src, im = Image.open(stg / cur).convert('RGBA'), Image.new('RGBA', (67, 31))
    im.paste(src.crop((503, 256, 545, 273)), (0, 0)); im.paste(src.crop((518, 274, 541, 305)), (42, 0)); im.putpixel((66, 0), (255,) * 4)
    (out / 'swipe.stx').write_bytes(encode(im)[0])
    written.append(out / 'swipe.stx')
    cut('giftbox.stx', (176, 160), ('art/LooseSprites/Giftbox.png', (0, 0, 176, 160), (0, 0)))
    cut('bookanim.stx', (1024, 64), ('art/LooseSprites/Book_Animation.png', (0, 0, 1024, 64), (0, 0)))
    cut('totems.stx', (100, 60), (c16, (144, 249, 186, 256), (0, 0)), (cur, (648, 1045, 700, 1078), (0, 8)), (cur, (359, 1437, 373, 1451), (52, 0)),
        (cur, (377, 1438, 386, 1447), (66, 0)), (cur, (257, 1436, 266, 1449), (76, 0)), (cur, (268, 1436, 279, 1449), (86, 0)),
        (cur, (161, 320, 257, 336), (0, 44)))
    bat = stg / 'art/LooseSprites/Bat.png'   # drawn at a quarter of its size (BatTemporarySprite, scale 1)
    (out / 'cavebat.stx').write_bytes(encode(Image.open(bat).convert('RGBA').resize((64, 16), Image.BOX))[0])
    written.append(out / 'cavebat.stx')
    cut('steam.stx', (64, 64), ('art/LooseSprites/steamAnimation.png', (0, 0, 64, 64), (0, 0)))
    # LightSource textures, a quarter of the size: 1 texel = 1 world px at radius 1
    for i, s in ((1, 'lantern'), (2, 'windowLight'), (4, 'sconceLight'), (5, 'greenLight'), (6, 'indoorWindowLight'), (7, 'projectorLight'),
                 (8, 'fishTankLight'), (9, 'treeLights'), (10, 'pinpointLight')):
        p = stg / f'art/LooseSprites/Lighting/{s}.png'
        im = Image.open(p).convert('RGBA')
        im = im.resize((round(im.width / 4), round(im.height / 4)), Image.Resampling.BOX)
        (out / f'light{i}.stx').write_bytes(encode(im)[0])
        written.append(out / f'light{i}.stx')
    return written


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    print(len(recut_items(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')), 'files')
