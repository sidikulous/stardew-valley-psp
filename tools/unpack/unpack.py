#!/usr/bin/env python3
"""The pictures and data of your copy of the game -> staging/. The maps: unpack_maps.py, the other languages: unpack_lang.py.

  python3 tools/unpack/unpack.py CONTENT STAGING

Only the English files ("<name>.<ll-CC>.xnb" is a translation):
  textures/<name>.png + .meta.json      sheets that pack_all.py packs as they are
  textures/<font>.png + .font.json      the fonts: a picture and the measures of each character
  data/{crops,objects,strings_objects,weapons}.json
  data/<Content path>.json              all of Data, Strings, Characters/Dialogue and Characters/schedules
  art/<Content path>.png + .meta.json   sheets for the single packers. They keep their path, so that no two have the same name"""
import re, sys
from pathlib import Path
from xnb import load, write_json

SEASONS = 'spring', 'summer', 'fall', 'winter'
TEXTURES = [f'Maps/{s}_{n}' for s in SEASONS for n in ('outdoorsTileSheet', 'outdoorsTileSheet2', 'outdoorTileSheet_extra')] + \
    ['Maps/' + n for n in 'springobjects MenuTiles townInterior townInterior_2 walls_and_floors paths farmhouse_tiles'.split()] + \
    ['TileSheets/' + n for n in 'Objects_2 crops tools weapons furniture'.split()] + ['TerrainFeatures/hoeDirt', 'TerrainFeatures/hoeDirtSnow', 'LooseSprites/Cursors', 'Buildings/houses'] + \
    ['Characters/Farmer/' + n for n in 'farmer_base hairstyles hairstyles2 shirts pants'.split()]
LOOSE = """Movies Concessions marnie_winter_dance terraria_cat SeaMonster WillysBoat SuspensionBridge SandDuggy ParrotPlatform GemBird Cloudy_Ocean_BG
    Cloudy_Ocean_BG_Night ForgeMenu FieldOfficeDonationMenu LightRays Bat AquariumFish raccoon_bundle_menu raccoon_circle_cutout DesertRacers
    troutDerbyLetterBG squidFestLetterBG parrots birds yellowLettersLogo Fence1 Fence2 Fence3 Fence5 letterBG daybg nightbg shadow swimShadow Billboard
    map map_summer map_fall map_winter Farm_ranching_map Farm_ranching_map_summer Farm_ranching_map_fall Farm_ranching_map_winter map_island
    boardGameBorder boardGame cowPhotos cowPhotosWinter textBox Cursors2 Cursors_1_6 temporary_sprites_1 steamAnimation Giftbox Book_Animation
    farm_ranching_icon JunimoNote BundleSprites JojaCDForm SpecialOrdersBoard emojis chatBox font_bold PrizeTicketMenu ControllerMaps CraneGame EmoteMenu tailoring dye_bench""".split()
SHEETS = """Craftables tools weapons bobbers BuffsIcons animations debris Projectiles emotes rain bushes critters fruitTrees SecretNotesImages
    mannequin_furniture FreeCactuses ChairTiles companions Mannequins""".split()
FURNITURE = 'furniture furniture_2 furniture_3 joja_furniture junimo_furniture retro_furniture wizard_furniture'.split()
GAMES = 'jojacorps Intro Clouds TitleButtons treestrip MaruComet MineCart Darts'.split() + [s + '_boatJourneyMap' for s in SEASONS]


def write_picture(tex, base, compress=1):
    """<base>.png and <base>.meta.json"""
    base.parent.mkdir(parents=True, exist_ok=True)
    tex.image().save(f'{base}.png', compress_level=compress)
    write_json(Path(f'{base}.meta.json'), {'w': tex.w, 'h': tex.h}, None)


def write_font(font, folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    tex = font.texture
    tex.image().save(folder / f'{name}.png', compress_level=1)
    names = 'sx', 'sy', 'sw', 'sh', 'ox', 'oy', 'a', 'b', 'c'          # in the picture, from the pen, the width: a + b + c + spacing
    write_json(folder / f'{name}.font.json', {'atlas': f'{tex.w}x{tex.h}', 'line': font.line, 'spacing': font.spacing, 'def': ord(font.default or '?'),
                                              'glyphs': [{'ch': c, **dict(zip(names, g))} for c, g in font.glyphs.items()]}, None)


def main(content, out):
    def english(folder, deep=True):
        files = (content / folder).rglob('*.xnb') if deep else (content / folder).glob('*.xnb')
        return sorted(f.relative_to(content).as_posix()[:-4] for f in files if not re.search(r'\.[a-z]{2}-[A-Z]{2}\.xnb$', f.name))

    def art(rel): write_picture(load(content / (rel + '.xnb')), out / 'art' / rel)
    n = 0
    for rel in TEXTURES:
        write_picture(load(content / (rel + '.xnb')), out / 'textures' / rel.rsplit('/', 1)[1])
    write_picture(load(content / 'Buildings/Shipping Bin.xnb'), out / 'textures/shipping_bin')
    write_font(load(content / 'Fonts/SpriteFont1.xnb'), out / 'textures', 'dialoguefont')      # Game1.dialogueFont, for the clock
    write_font(load(content / 'Fonts/SmallFont.xnb'), out / 'textures', 'smallfont')
    for rel, name in (('Data/Crops', 'crops'), ('Data/Objects', 'objects'), ('Strings/Objects', 'strings_objects'), ('Data/Weapons', 'weapons')):
        write_json(out / f'data/{name}.json', load(content / (rel + '.xnb')))
    for rel in [f for d in ('Data', 'Strings', 'Characters/Dialogue', 'Characters/schedules') for f in english(d)]:
        write_json(out / f'data/{rel}.json', load(content / (rel + '.xnb')))
        n += 1
    fixed = ['Maps/MovieTheaterScreen_TileSheet', 'Maps/MenuTilesUncolored'] + ['TileSheets/' + s for s in SHEETS] + \
        [f'TileSheets/{f}{e}' for f in FURNITURE for e in ('', 'Front')] + ['Minigames/' + g for g in GAMES] + ['LooseSprites/' + s for s in LOOSE]
    found = [f for d, deep in (('Characters/Farmer', True), ('Characters', False), ('Characters/Monsters', True), ('Portraits', False), ('Animals', True), ('Buildings', True),
                               ('TerrainFeatures', True), ('LooseSprites/Lighting', True)) for f in english(d, deep)]
    for rel in dict.fromkeys(fixed + found): art(rel)
    print(f'{len(TEXTURES) + 1} textures, {n} data files, {len(set(fixed + found))} pictures')


if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
