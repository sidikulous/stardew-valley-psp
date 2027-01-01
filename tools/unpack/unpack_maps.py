#!/usr/bin/env python3
"""The maps of your copy of the game and every tilesheet they can draw with -> staging/.

  python3 tools/unpack/unpack_maps.py CONTENT STAGING

  maps/<name>.map.json        each map of MAPS, and the levels of the mine as Mines_<n>
  maps/ov/, maps/volcano/     pieces that the game pastes into those maps (pack_map.py OVERRIDES), and the parts of a volcano floor (pack_volcano.py)
  maptex/<sheet>.png + .meta.json    the tilesheets, in a folder of their own: pack_all.py packs only the tiles in use
A tilesheet with a season in its name comes with the other three seasons (GameLocation.GetSeasonalTilesheetName).
A map: {name, w, h, tileSize, tilesheets, layers {name: [gid or -1]}, layerOrder, layerProps, props {layer: {"x,y": ...}}, mapProps, anims {layer: {"x,y": {interval, frames}}}}"""
import posixpath, re, sys
from pathlib import Path
from unpack import SEASONS, write_picture
from xnb import load, read_map, write_json

MAPS = """Farm Farm_Fishing Farm_Foraging Farm_Mining Farm_Combat Farm_FourCorners Farm_Island Farm_Ranching FarmHouse FarmHouse1 FarmHouse2
    FarmHouse1_marriage FarmHouse2_marriage FarmCave Greenhouse BusStop Town Beach Mountain Forest Backwoods Railroad Woods Tunnel SeedShop JojaMart
    Saloon Hospital HarveyRoom Blacksmith ArchaeologyHouse CommunityCenter_Ruins FishShop AnimalShop MarnieBarn ScienceHouse SebastianRoom MaruBasement
    Mine AdventureGuild SamHouse HaleyHouse JoshHouse ManorHouse Trailer LeahHouse ElliottHouse WizardHouse WizardHouseBasement Tent Sunroom
    BathHouse_Entry BathHouse_MensLocker BathHouse_WomensLocker BathHouse_Pool Sewer Desert SandyHouse SkullCave Barn Barn2 Barn3 Coop Coop2 Coop3 Shed
    Shed2 CommunityCenter_Refurbished CommunityCenter_Joja AbandonedJojaMart MovieTheater MovieTheaterScreen BugLand Club WitchSwamp WitchHut
    WitchWarpCave Summit Trailer_big Cellar MermaidHouse Submarine MasteryCave LewisBasement BoatTunnel SlimeHutch Beach-NightMarket Desert-Festival
    Beach-Jellies Beach-Jellies2 Beach-Luau Beach-Luau2 Forest-FlowerFestival Forest-FlowerFestival2 Forest-IceFestival Forest-IceFestival2
    Town-Christmas Town-Christmas2 Town-EggFestival Town-EggFestival2 Town-Fair Town-Fair2 Town-Halloween Town-Halloween2 Island_S Island_SE
    IslandSouthEastCave IslandSouthEastCave_pirates Island_E Island_Hut Island_Shrine Island_W IslandFarmHouse Island_FarmCave IslandWestCave1 Island_N
    IslandNorthCave1 Island_FieldOffice Island_CaptainRoom Caldera QiNutRoom LeoTreeHouse HarveyBalloon SamShow Stadium NightSceneMaruMap
    NightSceneMaruMap2 SebastianRide SebastianMountain Darkroom EmilyDreamscape ElliottSea FishingGame TargetGame""".split()
OVERRIDES = """Town-TrashGone Town-DogHouse Town-Theater Town-TheaterCC Town-TheaterCC-Halloween2 Forest_RaccoonHouse Forest_RaccoonStump Forest-SewerClean
    Forest_FishingDerbySign Forest_FishingDerbySign_Revert Forest_FishingDerby Forest_FishingDerby_Revert Beach_SquidFest Beach_SquidFest_Revert
    Beach_SquidFestSign_Revert Backwoods_GraveSite Backwoods_Staircase SkullCaveAltar Island_Resort Island_Bridge_Broken Island_Bridge_Repaired
    Island_N_Trader Island_W_Obelisk Island_House_Restored Island_House_Bin Island_House_Cave RefurbishedSaloonRoom Mountain-BridgeFixed
    Mountain_Shortcuts Farm_Greenhouse_Dirt Farm_Greenhouse_Dirt_FourCorners spouseRooms spousePatios FarmHouse_Bedroom_Normal FarmHouse_Bedroom_Open
    FarmHouse_Cellar FarmHouse_CornerRoom_Add FarmHouse_CornerRoom_Remove FarmHouse_Cubby_Add FarmHouse_Cubby_Remove FarmHouse_DiningRoomWall_Add
    FarmHouse_DiningRoomWall_Remove FarmHouse_DiningRoom_Add FarmHouse_DiningRoom_Remove FarmHouse_ExtendedCornerRoom_Add
    FarmHouse_ExtendedCornerRoom_Remove FarmHouse_FarUpperRoom_Add FarmHouse_FarUpperRoom_Remove FarmHouse_SouthernRoom_Add FarmHouse_SouthernRoom_Remove
    FarmHouse_Crib_0 FarmHouse_Crib_1""".split()
# VolcanoDungeon: the tiles of a floor and the pieces it pastes in. The floors themselves are pictures: VolcanoLayouts/Layouts
VOLCANO = """VolcanoTemplate Volcano_SetPieces_3 Volcano_SetPieces_4 Volcano_SetPieces_8 Volcano_SetPieces_16 Volcano_SetPieces_32 Volcano_Well Volcano_DwarfShop""".split()
# MineShaft.loadLevel, levels 1 to 120: 20 when level % 40 is 20, 10 when level % 10 is 0, else level % 40; 120 is its own. From the 120th level on also 40 to 60.
# Level 30 uses 10. 77377 is the quarry's mine. The Skull Cavern uses the same maps.
MINE_LEVELS = [n for n in range(1, 61) if n != 30] + [120, 77377]
# the sheets that MineShaft.loadLevel puts in place of the first one
MINE_THEMES = """mine mine_dark mine_frost mine_frost_dark mine_lava mine_lava_dark mine_slime mine_quarryshaft mine_dangerous mine_dark_dangerous mine_frost_dangerous
    mine_frost_dark_dangerous mine_lava_dangerous mine_lava_dark_dangerous mine_slime_dangerous mine_desert mine_desert_dark mine_desert_dangerous mine_desert_dark_dangerous
    mine_dino""".split()
LAYERS = 'Back', 'Buildings', 'Paths', 'Front', 'AlwaysFront'


def main(content, out):
    owner = {}                                    # name of a sheet -> its path: two sheets must not share a name

    def texture(rel):
        name = posixpath.basename(rel)
        if owner.setdefault(name, rel) != rel: raise ValueError(f'two tilesheets with the name {name}: {rel}, {owner[name]}')
        if not (out / f'maptex/{name}.meta.json').exists() or rel not in done:
            write_picture(load(content / (rel + '.xnb')), out / 'maptex' / name)
            done.add(rel)
        return name

    def convert(rel, name, folder='maps', mine=False):
        m = read_map(load(content / (rel + '.xnb')))
        back = next(la for la in m['layers'] if la['id'] == 'Back')
        w, h = (max(la['size'][i] for la in m['layers']) for i in (0, 1))
        top = {}                                  # tiles may use rows below the size that the sheet declares
        for la in m['layers']:
            for t in la['tiles']:
                for sheet, i in t['anim'][1] if 'anim' in t else [(t['sheet'], t['index'])]:
                    top[sheet] = max(top.get(sheet, -1), i)
        gid, sheets, first = 0, [], {}
        for i, s in enumerate(m['sheets']):
            src = posixpath.normpath(posixpath.join(posixpath.dirname(rel), s['image'].replace('\\', '/')))
            tex = texture(src)
            if season := re.fullmatch(r'(?:spring|summer|fall|winter)(_.*)', tex):
                for z in SEASONS: texture(f'{posixpath.dirname(src)}/{z}{season[1]}')
            if mine and i == 0:
                if s['id'] != 'mine': raise ValueError(f'{rel}: the first tilesheet is {s["id"]}, not mine')
                for t in MINE_THEMES: texture('Maps/Mines/' + t)
            tiles, props = {}, {}                 # "@TileIndex@<i>@<key>": a property of one tile of the sheet
            for k, v in s['props'].items():
                if p := re.match(r'@TileIndex@(\d+)@(.+)', k): tiles.setdefault(p[1], {})[p[2]] = v
                elif not k.startswith('@TileIndex@'): props[k] = v
            sw, sh = s['sheet']
            sheets.append({'id': i, 'name': s['id'], 'imageSource': f'maptex/{tex}.png', 'content': src, 'sheetW': sw, 'sheetH': sh, 'firstGid': gid,
                           'tileW': s['tile'][0], 'tileH': s['tile'][1], 'margin': dict(zip('wh', s['margin'])), 'spacing': dict(zip('wh', s['spacing'])),
                           'props': props, 'tileIndexProps': tiles})
            first[s['id']] = gid
            gid += max(sw * sh, top.get(s['id'], -1) + 1)
        layers, props, anims, layer_props = {}, {}, {}, {}
        for la in m['layers']:
            n = la['id']
            if la['tile'] != back['tile'] or n in layers: raise ValueError(f'{rel}: layer {n}')
            a = layers[n] = [-1] * (w * h)
            props[n], layer_props[n] = {}, {**la['props'], 'visible': la['visible']}
            for t in la['tiles']:
                a[t['y'] * w + t['x']] = first[t['sheet']] + t['index']
                at = f'{t["x"]},{t["y"]}'
                if t['props']: props[n][at] = t['props']
                if 'anim' in t: anims.setdefault(n, {})[at] = {'interval': t['anim'][0], 'frames': [first[s] + i for s, i in t['anim'][1]]}
        order = list(layers)
        for n in LAYERS:
            layers.setdefault(n, [-1] * (w * h))
            props.setdefault(n, {})
        write_json(out / folder / f'{name}.map.json', {'name': name, 'w': w, 'h': h, 'tileSize': back['tile'][0], 'tilesheets': sheets, 'layers': layers, 'layerOrder': order,
                                                       'layerProps': layer_props, 'props': props, 'mapProps': m['props'], 'anims': anims}, None)
    done = set()
    for n in MAPS: convert(f'Maps/{n}', n)
    for n in OVERRIDES: convert(f'Maps/{n}', n, 'maps/ov')
    for n in VOLCANO: convert(f'Maps/Mines/{n}', n, 'maps/volcano')
    for n in MINE_LEVELS: convert(f'Maps/Mines/{n}', f'Mines_{n}', mine=True)
    # Data/AdditionalWallpaperFlooring; the sunroom in rain or dark; the theater under Joja; the volcano's floors
    for t in 'Maps/wallpapers_2 Maps/floors_2 Maps/CarolineGreenhouseTiles_rainy Maps/MovieTheaterJoja_TileSheet VolcanoLayouts/Layouts'.split(): texture(t)
    print(f'{len(MAPS) + len(OVERRIDES) + len(VOLCANO) + len(MINE_LEVELS)} maps, {len(done)} tilesheets')


if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
