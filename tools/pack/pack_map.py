#!/usr/bin/env python3
"""map.json -> .smp (SMP2) + per-map tile atlas(es)   (byte layout = src/engine/tilemap.c), little-endian.

SMP2 = one header + sections, every section a multiple of 4 bytes (the engine reads the whole file with one
fread into one block and points into it; nothing is parsed per tile):
    0  char[4] "SMP2"
    4  u16 width (tiles) | 6 u16 height | 8 u16 tile_px | 10 u16 nlayers
    12 u16 ntypes | 14 u16 acols (atlas cells per row) | 16 u16 nsheets | 18 u16 nwarps
    20 u32 nanims | 24 u32 nframes | 28 u32 nidxprops | 32 u32 ncellprops | 36 u32 nmapprops
    40 u32 strbytes | 44 u32 atlas (string: texture path the engine loads, e.g. "assets/town_spring_t.stxi")
    48 strtab     u8[strbytes]: NUL-terminated UTF-8 strings, deduplicated; offset 0 is "" (padded to 4)
       sheets     nsheets  x {u32 id; u16 sheet_w; u16 sheet_h}   tilesheet id (e.g. "Town") + size in tiles
       types      ntypes   x {u16 sheet; u16 index; u32 prop_first; u32 prop_n}
                  tile type t = atlas cell t at (t % acols, t / acols): the ORIGINAL (tilesheet, tile index)
                  and its tileset properties (TileIndexProperties) idxprops[prop_first .. +prop_n)
       idxprops   nidxprops x {u32 key; u32 value}
       layers     nlayers  x {u32 name; u8 group; u8 visible; u16 sort; u32 cprop_first; u32 cprop_n}
                  every tBIN layer in file order (Back2, Front3, ... kept, never merged). group/sort =
                  GameLocation.SortLayers: id = Back|Buildings|Front|AlwaysFront + "" or an int suffix ->
                  group 0..3, sort = that int (0 if none); anything else (Paths) = group 4, never drawn
       grids      nlayers x u16[w*h] row-major: 0xFFFF empty, 0x8000|a animated tile a, else a type (pad to 4)
       cellprops  ncellprops x {u32 cell (y*w+x); u32 key; u32 value}  per-map-tile Properties, layer by
                  layer (layers[l].cprop_first/n), cells ascending, tBIN order within a cell
       anims      nanims  x {u32 interval_ms; u32 frame_first; u32 nframes}  (xTile AnimatedTile)
       frames     nframes x u16 type (pad to 4)
       mapprops   nmapprops x {u32 key; u32 value}    every map property (Warp, NPCWarp, Doors, Light, ...)
       warps      nwarps x {s16 srcx, srcy, dstx, dsty; u32 target; u32 flags}  flags 1 = NPCWarp
                  GameLocation.updateWarps order: NPCWarp groups, then Warp; a malformed 5-group is skipped
                  (the game logs + skips it too). src may be off-map (exits sit one tile past the edge).
Property values are strings exactly as the game sees them (xTile PropertyValue.ToString: bool -> "True"/"False",
int -> decimal). Lookups (doesTileHaveProperty) check the cell's Properties, then the tile type's.

Tile types: every distinct (tilesheet, index) a map can show: all layer cells and animation frames, plus the
tiles game code places at runtime on that location (RUNTIME below, from the 1.6 decomp), the closed-door Front
tiles of every "Doors" entry (InteriorDoor.closeDoorTiles: index - sheetW, index - 2*sheetW on the door's sheet),
every DayTiles/NightTiles index (GameLocation: tile.TileIndex = n on the tile's own sheet), and whole sheets
for DecoratableLocation wallpaper/flooring. Types are ordered by (tilesheet order, index) so atlas pages stay
palette-coherent. Atlas = cells row-major, acols = min(ntypes, 512/tile_px); taller than 512 px -> pages
(<name>.stxi + <name>.p<r>_0.stx, pack_texture.py's paging; gfx.c remaps src rects onto pages), so a map may
have any number of types (< 0x8000).

       overrides  optional, after the warps (absent: the file ends there): u32 novr, nops, nprops, 0;
                  novr x {u32 name; u32 op_first; u32 op_n}  one GameLocation.ApplyMapOverride call each (OVERRIDES)
                  nops x {u32 cell; u16 layer; u16 grid value; u32 prop_first; u32 prop_n}  ascending (layer, cell)
                  nprops x {u32 key; u32 value}   the replaced cell's own Properties
                  Applying one = writing its grid values. Its sheets, layers and tiles are already in the tables above.

Atlas variants (same type order, same cells, only pixels differ; the engine swaps with eng_map_set_atlas):
  seasonal  maps GameLocation.updateSeasonalTileSheets swaps (map property Outdoors, not Desert): every sheet
            renamed by GetSeasonalTilesheetName -> <stem>_<season>_t.stx[i] for spring/summer/fall/winter; a
            missing season image keeps the as-authored sheet (the game catches the load error the same way).
            The .smp names the season matching the as-authored sheets (normally spring); no <stem>_t.stx then.
  other     <stem>_t.stx[i].
  mines     pack_all.py: one shared atlas per MineShaft theme (see pack_all.py), types = the whole "mine" sheet.
Missing tilesheet image -> error (no placeholder art). Tiles outside a variant's image -> transparent, logged.

usage: pack_map.py in.map.json textures_dir out.smp [--sheet-prefix assets/]
"""
import json, re, struct, sys
from pathlib import Path
from PIL import Image
from pack_texture import picture, stx_bytes, PAGE

SEASONS = ('spring', 'summer', 'fall', 'winter')
GROUP_KEYS = ('Back', 'Buildings', 'Front', 'AlwaysFront')   # GameLocation.SortLayers dictionary order
G_NONE = 4
EMPTY, ANIM = 0xFFFF, 0x8000
_INT = re.compile(r'^\s*[+-]?\d+\s*$')                           # C# int.TryParse (default NumberStyles.Integer)

# Tiles game code places at runtime (setMapTile / setAnimatedMapTile / Tiles[..] = new / TileIndex =), per map
# name: (tilesheet id, indices). Source: 1.6 decomp, file:method in each comment.
_NOTE = [1824, 1825, 1826, 1827, 1828, 1829, 1830, 1831, 1832, 1833]     # CommunityCenter.getJunimoNoteTileFrames, not area 5
# every farm type's map: (Farm.GetGreenhouseStartLocation's piece and corner or None, Farm.GetSpouseOutdoorAreaCorner)
FARMS = {'Farm': (('Farm_Greenhouse_Dirt', 25, 10), (69, 6)), 'Farm_Fishing': (None, (69, 6)), 'Farm_Foraging': (None, (69, 6)),
         'Farm_Mining': (('Farm_Greenhouse_Dirt', 25, 10), (69, 6)), 'Farm_Combat': (('Farm_Greenhouse_Dirt', 25, 10), (69, 6)),
         'Farm_FourCorners': (('Farm_Greenhouse_Dirt_FourCorners', 36, 29), (69, 6)), 'Farm_Island': (None, (79, 2)),
         'Farm_Ranching': (None, (88, 5))}
RUNTIME = {
    'MovieTheater': [('movieTheater_tileSheet', [192, 193, 199, 200, 201, 202, 203, 204, 205, 208, 209, *range(215, 224), 225, *range(231, 240), 241, *range(247, 256)])],   # MovieTheater.addSpecificRandomNPC
    'Island_W': [('untitled tile sheet', [771, 739])],                 # IslandWest.ApplyFarmHouseRestore: the mailbox
    'IslandWestCave1': [('untitled tile sheet', [31, 33])],            # IslandWestCave1.UpdateActivationTiles
    'Island_S': [('untitled tile sheet', [1405, 1437])],               # IslandSouth.ApplyResortRestore: the changing rooms' doors
    'Island_SE': [('untitled tile sheet', [39]), ('untitled tile sheet3', [3, 4, 5, 6, 7, 8, 35, 36, 67, 68, 99, 131])],   # IslandSouthEast: the mermaid's stones, the pirates' door
    'Island_Shrine': [('untitled tile sheet3', [142, 143, 144])],      # IslandShrine.ApplyFinishedTiles
    **{f: [('untitled tile sheet', [812, 838])] for f in FARMS},       # GreenhouseBuilding.DrawEntranceTiles
    'Town': [('Town', [2000, 2001, 2032, 2033]),                      # Town.crackOpenAbandonedJojaMartDoor
             ('Town', [2045, 2046, 2047, 2013, 2014, 2015, 2034, 2002]),   # Town special orders board
             ('Town', [1562] + [1336 + dx + dy * 32 for dy in range(6) for dx in range(8)]),   # Town.showImprovedPamHouse
             ('Landscape', [360, 385, 436, 411, 509, 217, 1683, 1658, 1659]),   # Town.showTownCommunityUpgradeShortcuts
             ('v16_landscape2', [12])],
    'Mountain': [('untitled tile sheet2', [197, 213, 229])],           # Mountain.ApplyTreehouseIfNecessary
    'Woods': [('untitled tile sheet', [0, 1115, 1116, 1117, 1118])],   # Woods.updateStatueEyes + lost items shop
    'HaleyHouse': [('1', [2173, 2141, 219])],                           # GameLocation.MakeMapModifications 'H'
    'ManorHouse': [('1', [635, 604]), ('untitled tile sheet2', [109, 77, 110])],   # ManorHouse.MakeMapModifications
    'Sewer': [('st', [84, 1])],                                         # Sewer.MakeMapModifications (Krobus)
    'FarmHouse2_marriage': [('untitled tile sheet', [229, 87])],        # FarmHouse._ApplyRenovations: corner room + spouse room
    'WizardHouse': [('untitled tile sheet', [2143])],                   # WizardHouse.MakeMapModifications
    'Beach': [('untitled tile sheet', [107, 301, 336]),                 # Beach bridge fix / forest edge
              ('zzzzz_Beach_SquidFest_16', [51, 43])],                  # Beach.MakeMapModifications, the second day
    'WitchSwamp': [('wt', [10])],                                       # GameLocation.MakeMapModifications
    'WitchHut': [('untitled tile sheet', [113])],
    'SlimeHutch': [('untitled tile sheet', [2134, 2135])],              # SlimeHutch.UpdateWhenCurrentLocation: troughs dry and wet
    'LeahHouse': [('untitled tile sheet', [1453, 1454])],               # changeMapTile in Data/Events/LeahHouse
    'AbandonedJojaMart': [('indoor', _NOTE)],
    'CommunityCenter_Ruins': [('indoors2', [5]),                        # CommunityCenter.doShowMissedRewardsChest
                              ('indoors', [1741, 1773, 1805, 1824, 1825, 1826, 1827, 1828, 1829, 1830, 1831,
                                           1832, 1833])],                # CommunityCenter.getJunimoNoteTileFrames
}
# Tiles in a rectangle whose index game code raises: (layers, rect, by, (sheet, only above this index) or None).
SHIFTS = {'Town': [(('Buildings', 'Front'), (69, 66, 8, 3), 842, None),                        # Town.showImprovedPamHouse
                   (('Back', 'Buildings', 'Front', 'AlwaysFront'), (47, 11, 12, 10), 12, ('Town', 1200)),   # refurbishCommunityCenter
                   (('Back', 'Buildings', 'Front', 'AlwaysFront'), (90, 42, 12, 10), 20, ('Town', 1200))]}  # showDestroyedJoja
# DecoratableLocation (FarmHouse, Shed): setWallpaper/setFloor may place any index of these sheets.
# GetWallAndFloorTilesheet adds the sets of Data/AdditionalWallpaperFlooring as sheets of their own.
PAPER_SHEETS = {'x_WallsAndFloors_MoreWalls': 'Maps/wallpapers_2', 'x_WallsAndFloors_MoreFloors': 'Maps/floors_2'}
FULL_SHEETS = {m: ['walls_and_floors', *PAPER_SHEETS] for m in ('FarmHouse', 'FarmHouse1', 'FarmHouse2', 'FarmHouse1_marriage', 'FarmHouse2_marriage',
                                                                'IslandFarmHouse', 'Shed', 'Shed2')}

# GameLocation.ApplyMapOverride calls (and Mountain.restoreBridge), per host map: {override key: (map, source rect or None =
# the whole piece, dest x, y)}. "plain" = the bridge's own loop: every cell of Back/Buildings/Front replaced, null included.
_CC = {0: (0, 0, 22, 11), 1: (0, 12, 21, 17), 2: (35, 4, 9, 9), 3: (52, 9, 16, 12), 4: (45, 0, 15, 9), 5: (22, 13, 28, 9),
       7: (44, 10, 6, 3), 8: (22, 4, 13, 9)}                                          # CommunityCenter.getAreaBounds
# FarmHouse.loadSpouseRoom and Farm.addSpouseOutdoorArea: Data/Characters SpouseRoom / SpousePatio .MapSourceRect (x, y)
_ROOMS = dict(Abigail=(0, 0), Penny=(6, 0), Leah=(12, 0), Haley=(18, 0), Maru=(24, 0), Sebastian=(0, 9), Alex=(6, 9), Harvey=(12, 9),
              Elliott=(18, 9), Sam=(24, 9), Shane=(0, 18), Emily=(6, 18), Krobus=(12, 18))
_PATIOS = dict(Abigail=(0, 0), Penny=(4, 0), Leah=(8, 0), Haley=(12, 0), Maru=(16, 0), Sebastian=(0, 4), Alex=(4, 4), Harvey=(8, 4),
               Elliott=(12, 4), Sam=(16, 4), Shane=(0, 8), Emily=(4, 8))


def _rooms(x, y):
    return {f'spouseRoom_{n}': ('spouseRooms', (rx, ry, 6, 9), x, y) for n, (rx, ry) in _ROOMS.items()}


# Event.ChangeToTemporaryMap: a town festival's map is a Town too, so Town.MakeMapModifications changes it the same way
TOWN_FESTIVALS = [f'Town-{n}{y}' for n in ('EggFestival', 'Fair', 'Halloween', 'Christmas') for y in ('', '2')]
RUNTIME.update((m, RUNTIME['Town']) for m in TOWN_FESTIVALS)
SHIFTS.update((m, SHIFTS['Town']) for m in TOWN_FESTIVALS)

# FarmHouse: _ApplyRenovations and AddCellarTiles paste whole pieces, UpdateChildRoom puts the crib in GetCribBounds
_HOUSE2 = {**{f'FarmHouse_{r}': (f'FarmHouse_{r}', None, 0, 0) for r in (
    'Cellar', 'Bedroom_Normal', 'Bedroom_Open', 'SouthernRoom_Add', 'SouthernRoom_Remove', 'CornerRoom_Add', 'CornerRoom_Remove',
    'DiningRoom_Add', 'DiningRoom_Remove', 'Cubby_Add', 'Cubby_Remove', 'FarUpperRoom_Add', 'FarUpperRoom_Remove',
    'ExtendedCornerRoom_Add', 'ExtendedCornerRoom_Remove', 'DiningRoomWall_Add', 'DiningRoomWall_Remove')},
    **{f'FarmHouse_Crib_{i}': (f'FarmHouse_Crib_{i}', None, 30, 12) for i in (0, 1)}}

OVERRIDES = {
    'Island_N': {'Island_Bridge_Broken': ('Island_Bridge_Broken', None, 31, 52), 'Island_Bridge_Repaired': ('Island_Bridge_Repaired', None, 31, 52),
                 'Island_N_Trader': ('Island_N_Trader', None, 32, 64)},
    'Island_S': {'Island_Resort': ('Island_Resort', None, 9, 15)},
    'Island_W': {'Island_W_Obelisk': ('Island_W_Obelisk', None, 71, 29), 'Island_House_Restored': ('Island_House_Restored', None, 74, 33),
                 'Island_House_Bin': ('Island_House_Bin', None, 90, 38), 'Island_House_Cave': ('Island_House_Cave', None, 95, 30)},
    'Town': {'Town-TrashGone': ('Town-TrashGone', None, 57, 68), 'Town-DogHouse': ('Town-DogHouse', None, 51, 65),
             'Town-TheaterCC': ('Town-TheaterCC', (46, 11, 15, 17), 46, 11), 'Town-Theater': ('Town-Theater', (84, 41, 27, 15), 84, 41)},
    'Forest': {'Forest_RaccoonHouse': ('Forest_RaccoonHouse', None, 53, 2), 'Forest_RaccoonStump': ('Forest_RaccoonStump', None, 53, 2),
               'Forest-SewerClean': ('Forest-SewerClean', None, 83, 97),
               'Forest_FishingDerbySign': ('Forest_FishingDerbySign', None, 69, 44),
               'Forest_FishingDerbySign_Revert': ('Forest_FishingDerbySign_Revert', None, 69, 44),
               'Forest_FishingDerby': ('Forest_FishingDerby', None, 63, 43),
               'Forest_FishingDerby_Revert': ('Forest_FishingDerby_Revert', None, 63, 43)},
    # Event.setUpPlayerControlSequence('iceFestival'): the raccoons' stump or house, in the 7x6 tiles at (53, 2)
    'Forest-IceFestival': {k: (k, (0, 0, 7, 6), 53, 2) for k in ('Forest_RaccoonHouse', 'Forest_RaccoonStump')},
    'Forest-IceFestival2': {k: (k, (0, 0, 7, 6), 53, 2) for k in ('Forest_RaccoonHouse', 'Forest_RaccoonStump')},
    'Beach': {'Forest_FishingDerbySign': ('Forest_FishingDerbySign', None, 15, 5),
              'Beach_SquidFestSign_Revert': ('Beach_SquidFestSign_Revert', None, 15, 5),
              'Beach_SquidFest': ('Beach_SquidFest', None, 11, 3), 'Beach_SquidFest_Revert': ('Beach_SquidFest_Revert', None, 11, 3)},
    'Mountain': {'Mountain-BridgeFixed': ('Mountain-BridgeFixed', 'plain', 92, 24), 'Mountain_Shortcuts': ('Mountain_Shortcuts', None, 0, 0)},
    'Backwoods': {'Backwoods_GraveSite': ('Backwoods_GraveSite', None, 0, 0), 'Backwoods_Staircase': ('Backwoods_Staircase', None, 0, 0)},
    'SkullCave': {'SkullCaveAltar': ('SkullCaveAltar', (0, 0, 5, 4), 10, 1), 'SkullCaveAltarDeactivated': ('SkullCave', (10, 1, 5, 4), 10, 1)},
    'Saloon': {'RefurbishedSaloonRoom': ('RefurbishedSaloonRoom', None, 32, 1)},
    **{f: {**({g[0]: (g[0], None, g[1], g[2])} if g else {}),
           **{f'spousePatio_{n}': ('spousePatios', (x, y, 4, 4), *at) for n, (x, y) in _PATIOS.items()}} for f, (g, at) in FARMS.items()},
    # FarmHouse.updateMap: a married farmer's house is another map; the room hangs on its right side
    'FarmHouse1_marriage': _rooms(29, 1), 'FarmHouse2': _HOUSE2, 'FarmHouse2_marriage': {**_HOUSE2, **_rooms(50, 20)},
    'CommunityCenter_Ruins': {f'CommunityCenter_Refurbished{a}': ('CommunityCenter_Refurbished', r, r[0], r[1]) for a, r in _CC.items()},
}


for _m in TOWN_FESTIVALS:
    OVERRIDES[_m] = {k: v for k, v in OVERRIDES['Town'].items() if k != 'Town-TrashGone' or 'Fair' not in _m}
OVERRIDES['Town-Halloween2']['Town-TheaterCC-Halloween2'] = ('Town-TheaterCC-Halloween2', (46, 11, 15, 17), 46, 11)


def prop_str(v):
    """xTile PropertyValue.ToString() as C# prints it."""
    if isinstance(v, bool):
        return 'True' if v else 'False'
    if isinstance(v, float):
        return repr(v).removesuffix('.0') if v == int(v) else repr(v)
    return str(v)


def _find_png(textures_dir, src):
    """textures_dir: a dir or a list of dirs, searched in order (staging maptex/ then textures/)."""
    s = src.replace('\\', '/').removesuffix('.png')
    for d in [textures_dir] if isinstance(textures_dir, (str, Path)) else textures_dir:
        for cand in (s.rsplit('/', 1)[-1], s.replace('/', '_'), s):
            p = Path(d) / f'{cand}.png'
            if p.exists():
                return p
    return None


def layer_group(lid):
    for g, key in enumerate(GROUP_KEYS):
        if lid.startswith(key):
            rest = lid[len(key):]
            if rest == '' or _INT.match(rest):
                return g, int(rest) if rest else 0
    return G_NONE, 0


class StrTab:
    def __init__(self):
        self.off, self.buf = {'': 0}, bytearray(b'\0')

    def __call__(self, s):
        s = prop_str(s)
        if s not in self.off:
            self.off[s] = len(self.buf)
            self.buf += s.encode('utf-8') + b'\0'
        return self.off[s]


def seasonal_name(src, season):   # GameLocation.GetSeasonalTilesheetName
    d, _, f = src.replace('\\', '/').rpartition('/')
    m = re.match(r'^(spring|summer|fall|winter)(_.*)$', f)
    return (f'{d}/' if d else '') + season + m.group(2) if m else src


def seats(textures_dir, s, cols):
    """GameLocation.UpdateMapSeats: Data/ChairTiles rows of this sheet ("<image, spring_ for any season>/<x>/<y>") become the
    tile property "Seat" of those tiles, for mapseat.c."""
    dirs = textures_dir if isinstance(textures_dir, (list, tuple)) else [textures_dir]
    f = next((p for p in (Path(d).parent / 'data/Data/ChairTiles.json' for d in dirs) if p.exists()), None)
    if not f:
        return
    name = re.sub(r'^(summer|winter|fall)_', 'spring_', Path(s.get('content', s['imageSource'])).name.removesuffix('.png'))
    for k, v in json.loads(f.read_text(encoding='utf-8')).items():
        sheet, x, y = k.split('/')
        if sheet == name:
            if s.get('tileIndexProps') is None:
                s['tileIndexProps'] = {}
            s['tileIndexProps'].setdefault(str(int(y) * cols + int(x)), {})['Seat'] = v


def load_map(map_json, textures_dir):
    """map.json (unpack_maps.py) -> dict with sheets, layers of (sheet, index) cells."""
    m = json.loads(Path(map_json).read_text(encoding='utf-8'))
    w, h, ts = m['w'], m['h'], m.get('tileSize', 16)
    name = m.get('name') or Path(map_json).name.removesuffix('.map.json')
    sheets, gid = [], 0
    for s in m['tilesheets']:
        png = _find_png(textures_dir, s['imageSource'])
        if not png:
            raise FileNotFoundError(f'{name}: tilesheet image {s["imageSource"]!r} not in {textures_dir}')
        im = picture(png)
        sw, sh = s.get('sheetW', im.width // ts), s.get('sheetH', im.height // ts)
        if sw * ts > im.width or sw == im.width and sw != im.width // ts:   # sheetW given in pixels
            sw, sh = sw // ts, sh // ts
        first = s.get('firstGid', gid)
        seats(textures_dir, s, sw)
        sheets.append(dict(id=str(s.get('name', s.get('id', len(sheets)))), src=s.get('content', s['imageSource']),
                           png=png, im=im, w=sw, h=sh, first=first,
                           idx={int(k): v for k, v in (s.get('tileIndexProps') or {}).items()}))
        gid = first + sw * sh
    if name in FULL_SHEETS:
        for sid, src in PAPER_SHEETS.items():
            png = _find_png(textures_dir, src)
            im = picture(png)
            sheets.append(dict(id=sid, src=src, png=png, im=im, w=im.width // ts, h=im.height // ts, first=gid, idx={}))
            gid += im.width // ts * (im.height // ts)
    order = sorted(range(len(sheets)), key=lambda i: sheets[i]['first'])
    bounds = {i: (sheets[i]['first'], sheets[order[k + 1]]['first'] if k + 1 < len(order) else 1 << 30)
              for k, i in enumerate(order)}

    def locate(g):
        for i, (lo, hi) in bounds.items():
            if lo <= g < hi:
                return i, g - lo
        raise ValueError(f'{name}: gid {g} not in any tilesheet')

    lids = m.get('layerOrder') or list(m['layers'])
    layers = []
    for lid in lids:
        cells = m['layers'].get(lid) or [-1] * (w * h)
        if len(cells) != w * h:
            raise ValueError(f'{name} layer {lid}: {len(cells)} cells, expected {w * h}')
        anims = {}
        for key, a in ((m.get('anims') or {}).get(lid) or {}).items():
            x, y = map(int, key.split(','))
            anims[y * w + x] = (int(a['interval']), [locate(g) for g in a['frames']])
        cprops = {}
        for key, d in ((m.get('props') or {}).get(lid) or {}).items():
            x, y = map(int, key.split(','))
            cprops[y * w + x] = d
        g, sort = layer_group(lid)
        vis = ((m.get('layerProps') or {}).get(lid) or {}).get('visible', True)
        layers.append(dict(id=lid, group=g, sort=sort, visible=bool(vis),
                           cells=[locate(c) if c >= 0 else None for c in cells], anims=anims, props=cprops))
    return dict(name=name, w=w, h=h, ts=ts, sheets=sheets, layers=layers, mapProps=m.get('mapProps') or {})


def add_overrides(md, map_dir, textures_dir):
    """GameLocation.ApplyMapOverride for every OVERRIDES entry: the piece's sheets and layers join the host's, its cells
    become md['overrides'] = [(key, [(layer, cell, value, props)])]; value None = the tile goes, else as in a layer."""
    md['overrides'] = []
    for key, (piece, rect, dx, dy) in OVERRIDES.get(md['name'], {}).items():
        src = Path(map_dir) / 'ov' / f'{piece}.map.json'
        if not src.exists():
            src = Path(map_dir) / f'{piece}.map.json'
        o = load_map(src, textures_dir)
        season = FESTIVAL_SEASON.get(md['name'].rstrip('2'))
        for s in o['sheets'] if season else ():      # updateSeasonalTileSheets(override_map)
            png = _find_png(textures_dir, seasonal_name(s['src'], season))
            if png and png != s['png']:
                s.update(src=seasonal_name(s['src'], season), png=png, im=picture(png))
        plain, sheet = rect == 'plain', {}
        for i, s in enumerate(o['sheets']):
            j = next((j for j, h in enumerate(md['sheets']) if h['id'] == s['id'] and h['src'] == s['src']), None)
            if plain:
                j = 0             # Mountain.restoreBridge puts every tile on "outdoors"
            if j is None:         # GetAddedMapOverrideTilesheetId
                j = len(md['sheets'])
                md['sheets'].append(dict(s, id=f'zzzzz_{key}_{s["id"]}'))
            elif md['sheets'][j]['w'] * md['sheets'][j]['h'] < s['w'] * s['h']:
                h = md['sheets'][j]
                n = h['w'] * h['h']
                h.update(w=s['w'], h=s['h'], idx={**h['idx'], **{k: v for k, v in s['idx'].items() if k >= n}})
            sheet[i] = j
        lay = []
        for L in o['layers']:
            k = next((k for k, h in enumerate(md['layers']) if h['id'] == L['id']), None)
            if k is None and not plain:
                k = len(md['layers'])
                md['layers'].append(dict(L, cells=[None] * (md['w'] * md['h']), anims={}, props={}))
            lay.append(k)
        # source_rect null = the whole piece; the game reads nothing outside it and writes nothing outside the host
        x0, y0, w, h = (0, 0, o['w'], o['h']) if rect is None or plain else rect
        ops = []
        for x in range(w):
            for y in range(h):
                sx, sy, tx, ty = x0 + x, y0 + y, dx + x, dy + y
                if tx >= md['w'] or ty >= md['h'] or sx >= o['w'] or sy >= o['h']:
                    continue
                i, cell, seen = sy * o['w'] + sx, ty * md['w'] + tx, False
                for L, k in zip(o['layers'], lay):
                    if k is None or (plain and L['id'] not in ('Back', 'Buildings', 'Front')):
                        continue
                    a, c = L['anims'].get(i), L['cells'][i]
                    if not (seen or a or c or plain):
                        continue
                    seen = True
                    v = (a[0], [(sheet[s], n) for s, n in a[1]]) if a else (sheet[c[0]], c[1]) if c else None
                    ops.append((k, cell, v, {} if plain or v is None else L['props'].get(i, {})))
        if piece == 'spouseRooms':
            ops = spouse_room(md, key, ops, dx, dy, w, h)
        md['overrides'].append((key, sorted(ops, key=lambda op: op[:2])))


def spouse_room(md, key, ops, dx, dy, w, h):
    """FarmHouse.loadSpouseRoom: the house's Front tiles in the bottom row stay; the room's own lamps and windows
    (adjustMapLightPropertiesForLamp) become the map properties "Light@<key>", "DayTiles@<key>", ... for lights.c."""
    front = next(k for k, L in enumerate(md['layers']) if L['id'] == 'Front')
    ops = [op for op in ops if not (op[0] == front and op[1] // md['w'] == dy + h - 1 and md['layers'][front]['cells'][op[1]])]
    room = {(md['layers'][op[0]]['id'], op[1] % md['w'], op[1] // md['w']): op[2] for op in ops if op[2] and not isinstance(op[2][1], list)}
    props = {}
    for x in range(dx, dx + w):
        for y in range(dy, dy + h):
            for L in ('Buildings', 'Front'):
                v = room.get((L, x, y))
                if v and (L == 'Buildings' or y < dy + h - 1):
                    indoor_lamp(props, 'FarmHouse', md['sheets'][v[0]]['id'], L, x, y, v[1])
    md['mapProps'].update({f'{k}@{key}': v for k, v in props.items()})
    return ops


def change_prop(props, key, text):   # changeMapProperties: a substring test on the whole value, quirks included
    if key not in props:
        props[key] = text
    elif text not in prop_str(props[key]):
        props[key] = prop_str(props[key]) + ' ' + text


def indoor_lamp(props, name, sheet, L, x, y, t):
    """The indoor half of adjustMapLightPropertiesForLamp: tile t of that sheet at (x, y) of layer L."""
    def add(key, text):
        change_prop(props, key, text)

    def swap(L, x, y, day, night):
        add('DayTiles', f'{L} {x} {y} {day}')
        add('NightTiles', f'{L} {x} {y} {night}')

    if sheet != 'indoor':
        return
    if t == 1346:
        swap('Front', x, y, 1346, 1347)
        swap('Buildings', x, y + 1, 452, 453)
        add('Light', f'{x} {y} 4')
    elif t in (480, 826, 1344):
        swap(L, x, y, t, {480: 809, 826: 827, 1344: 1345}[t])
        add('Light', f'{x} {y} 4')
    elif t == 256 or t == 225 and 'BathHouse' not in name and 'Club' not in name and (name != 'SeedShop' or x not in (36, 37)):
        a, b, below = (1253, 1285, 288) if t == 256 else (1222, 1254, 257)
        swap(L, x, y, t, a)
        swap(L, x, y + 1, below, b)
        add('WindowLight', f'{x} {y} 4')
        add('WindowLight', f'{x} {y + 1} 4')


def load_lights(md):
    """GameLocation.loadLights + adjustMapLightPropertiesForLamp: the lamps and windows of the indoor sheets become
    Light / WindowLight / DayTiles / NightTiles map properties, as the game adds them right after loading the map."""
    name, w, h, props = md['name'], md['w'], md['h'], md['mapProps']
    outdoors = 'Outdoors' in props
    if (outdoors and not props.get('forceLoadPathLayerLights')) or name.startswith(('FarmHouse', 'IslandFarmHouse')):
        return
    lay = {L['id']: L['cells'] for L in md['layers']}

    def lamp(L, x, y):
        c = lay[L][y * w + x] if L in lay else None
        if not c:
            return
        sheet, t = md['sheets'][c[0]]['id'], c[1]
        if name.startswith(('Coop', 'Barn')):          # isFarmBuildingInterior: AnimalHouse
            night = {24: 26, 25: 12, 46: 53}.get(t)
            if sheet in ('Coop', 'barn') and night:
                change_prop(props, 'DayTiles', f'{L} {x} {y} {t}')
                change_prop(props, 'NightTiles', f'{L} {x} {y} {night}')
                if t == 24:
                    change_prop(props, 'WindowLight', f'{x} {y + 1} 4')
                    change_prop(props, 'WindowLight', f'{x} {y + 3} 4')
        elif t == 8 and L == 'Paths':
            change_prop(props, 'Light', f'{x} {y} 4')
        else:
            indoor_lamp(props, name, sheet, L, x, y, t)

    tiles = not outdoors and 'IgnoreLightingTiles' not in props
    for x in range(w):
        for y in range(h):
            for L in (('Front', 'Buildings') if tiles else ()) + ('Paths',):
                lamp(L, x, y)


def parse_warps(props):
    """GameLocation.updateWarps: NPCWarp then Warp, 5 fields 'x y Target tx ty'; bad groups skipped."""
    out = []
    for key, flag in (('NPCWarp', 1), ('Warp', 0)):
        t = prop_str(props[key]).split() if props.get(key) is not None else []
        for j in range(0, len(t), 5):
            g = t[j:j + 5]
            if len(g) < 5 or not all(_INT.match(g[k]) for k in (0, 1, 3, 4)):
                print(f'[pack_map] skipped malformed {key} group {g}', file=sys.stderr)
                continue
            out.append((int(g[0]), int(g[1]), int(g[3]), int(g[4]), g[2], flag))
    return out


def used_types(md, runtime=True):
    """Every (sheet, index) the map can show, in atlas order."""
    sid = {s['id']: i for i, s in enumerate(md['sheets'])}
    want = set()
    for L in md['layers']:
        want.update(c for c in L['cells'] if c)
        for _, fr in L['anims'].values():
            want.update(fr)
    for _, ops in md.get('overrides', []):
        for _, _, v, _ in ops:
            if v:
                want.update(v[1] if isinstance(v[1], list) else [v])
    if not runtime:
        return sorted(want)
    name, w = md['name'], md['w']
    for sheet, idxs in RUNTIME.get(name, []):
        want.update((sid[sheet], i) for i in idxs)
    for lids, (rx, ry, rw, rh), d, only in SHIFTS.get(name, []):
        for L in md['layers']:
            if L['id'] in lids:
                for y in range(ry, ry + rh):
                    for x in range(rx, rx + rw):
                        c = L['cells'][y * w + x]
                        if c and (not only or md['sheets'][c[0]]['id'] == only[0] and c[1] > only[1]):
                            want.add((c[0], c[1] + d))
    for sheet in FULL_SHEETS.get(name, []):
        s = md['sheets'][sid[sheet]]
        want.update((sid[sheet], i) for i in range(s['w'] * (s['im'].height // md['ts'])))
    lay = {L['id']: L for L in md['layers']}
    t = prop_str(md['mapProps'].get('Doors', '')).split()
    for j in range(0, len(t) - 3, 4):            # InteriorDoorDictionary: "x y sheet index" groups
        x, y = int(t[j]), int(t[j + 1])
        c = lay['Buildings']['cells'][y * w + x] if 'Buildings' in lay and 0 <= x < w and 0 <= y < md['h'] else None
        if c:
            sw = md['sheets'][c[0]]['w']
            want.update({c, (c[0], c[1] - sw), (c[0], c[1] - 2 * sw)})
    for key in ('DayTiles', 'NightTiles'):       # "Layer x y index" groups, index on the existing tile's sheet
        t = prop_str(md['mapProps'].get(key, '')).split()
        for j in range(0, len(t) - 3, 4):
            L, x, y = lay.get(t[j]), int(t[j + 1]), int(t[j + 2])
            c = L['cells'][y * w + x] if L and 0 <= x < w and 0 <= y < md['h'] else None
            if c:
                want.add((c[0], int(t[j + 3])))
    for key, v in md['mapProps'].items():        # the spouse rooms' own, all on "indoor" (spouse_room)
        if key.startswith(('DayTiles@', 'NightTiles@')):
            want.update((sid['indoor'], int(i)) for i in v.split()[3::4])
    return sorted(want)


def paint_atlas(md, types, acols, images, notes, label=None):
    """images: sheet index -> RGBA Image for this variant."""
    ts, outside = md['ts'], {}
    rows = max(1, -(-len(types) // acols))
    atlas = Image.new('RGBA', (acols * ts, rows * ts), (0, 0, 0, 0))
    for t, (si, idx) in enumerate(types):
        im, sw = images[si], md['sheets'][si]['w']
        sx, sy = idx % sw * ts, idx // sw * ts
        if sx + ts > im.width or sy + ts > im.height:
            outside.setdefault(si, []).append(idx)
            continue
        atlas.paste(im.crop((sx, sy, sx + ts, sy + ts)), (t % acols * ts, t // acols * ts))
    for si, idx in outside.items():
        notes.append(f'{label or md["name"]}: {len(idx)} {md["sheets"][si]["id"]} cells {min(idx)}..{max(idx)} '
                     f'outside its {images[si].width}x{images[si].height} image: transparent')
    return atlas


def write_atlas(im, out_dir, stem):
    """<stem>.stx, or 512-row pages <stem>.p<r>_0.stx + <stem>.stxi (pack_texture.py paging). -> (files, name)"""
    out_dir = Path(out_dir)
    if im.height <= PAGE and im.width <= PAGE:
        p = out_dir / f'{stem}.stx'
        p.write_bytes(stx_bytes(im, True))
        (out_dir / f'{stem}.stxi').unlink(missing_ok=True)   # what an earlier size left behind
        return [p], p.name
    (out_dir / f'{stem}.stx').unlink(missing_ok=True)   # the engine would take it before the pages
    assert im.width <= PAGE
    rows, out = -(-im.height // PAGE), []
    for r in range(rows):
        p = out_dir / f'{stem}.p{r}_0.stx'
        p.write_bytes(stx_bytes(im.crop((0, r * PAGE, im.width, min(im.height, (r + 1) * PAGE))), True))
        out.append(p)
    idx = out_dir / f'{stem}.stxi'
    idx.write_bytes(b'STXI' + struct.pack('<5H', im.width, im.height, PAGE, rows, 1))
    return out + [idx], idx.name


def atlas_cols(md, ntypes):
    return max(1, min(ntypes, PAGE // md['ts']))


def write_smp(md, types, acols, atlas_ref, out_smp):
    w, h = md['w'], md['h']
    if len(types) >= ANIM:
        raise ValueError(f'{md["name"]}: {len(types)} tile types >= {ANIM}')
    st = StrTab()
    tix = {t: i for i, t in enumerate(types)}
    sheets = b''.join(struct.pack('<I2H', st(s['id']), s['w'], s['h']) for s in md['sheets'])
    idxprops, tbl = [], []
    for si, idx in types:
        p = md['sheets'][si]['idx'].get(idx, {})
        tbl.append(struct.pack('<2H2I', si, idx, len(idxprops), len(p)))
        idxprops += [(st(k), st(v)) for k, v in p.items()]
    lay, grids, cprops, anims, frames = [], [], [], [], []
    for L in md['layers']:
        g = [EMPTY] * (w * h)
        for i, c in enumerate(L['cells']):
            if c:
                g[i] = tix[c]
        for i in sorted(L['anims']):
            iv, fr = L['anims'][i]
            if len(anims) >= ANIM - 1:
                raise ValueError(f'{md["name"]}: too many animated tiles')
            g[i] = ANIM | len(anims)
            anims.append(struct.pack('<3I', iv, len(frames), len(fr)))
            frames += [tix[f] for f in fr]
        first = len(cprops)
        for i in sorted(L['props']):
            cprops += [(i, st(k), st(v)) for k, v in L['props'][i].items()]
        lay.append(struct.pack('<IBBH2I', st(L['id']), L['group'], L['visible'], L['sort'], first, len(cprops) - first))
        grids.append(struct.pack(f'<{w * h}H', *g))
    ovr, ops, oprops = [], [], []
    for key, cells in md.get('overrides', []):
        ovr.append(struct.pack('<3I', st(key), len(ops), len(cells)))
        for layer, cell, v, props in cells:
            g = EMPTY
            if v and isinstance(v[1], list):
                g = ANIM | len(anims)
                anims.append(struct.pack('<3I', v[0], len(frames), len(v[1])))
                frames += [tix[f] for f in v[1]]
            elif v:
                g = tix[v]
            ops.append(struct.pack('<I2H2I', cell, layer, g, len(oprops), len(props)))
            oprops += [(st(k), st(x)) for k, x in props.items()]
    if len(anims) >= ANIM - 1:
        raise ValueError(f'{md["name"]}: too many animated tiles')
    mprops = [(st(k), st(v)) for k, v in md['mapProps'].items()]
    warps = parse_warps(md['mapProps'])
    wsec = b''.join(struct.pack('<4h2I', sx, sy, dx, dy, st(t), f) for sx, sy, dx, dy, t, f in warps)
    aref = st(atlas_ref)
    pad = lambda b: bytes(b) + b'\0' * (-len(b) % 4)
    body = [pad(st.buf), sheets, b''.join(tbl), b''.join(struct.pack('<2I', *p) for p in idxprops), b''.join(lay),
            pad(b''.join(grids)), b''.join(struct.pack('<3I', *c) for c in cprops), b''.join(anims),
            pad(struct.pack(f'<{len(frames)}H', *frames)), b''.join(struct.pack('<2I', *p) for p in mprops), wsec]
    if ovr:
        body += [struct.pack('<4I', len(ovr), len(ops), len(oprops), 0), *ovr, *ops, *(struct.pack('<2I', *p) for p in oprops)]
    hdr = b'SMP2' + struct.pack('<8H7I', w, h, md['ts'], len(md['layers']), len(types), acols, len(md['sheets']),
                                len(warps), len(anims), len(frames), len(idxprops), len(cprops), len(mprops),
                                len(pad(st.buf)), aref)
    assert len(hdr) == 48
    Path(out_smp).write_bytes(hdr + b''.join(body))


# the event maps' only season: no point in shipping the other three atlases
FESTIVAL_SEASON = {'Town-EggFestival': 'spring', 'Forest-FlowerFestival': 'spring', 'Beach-Luau': 'summer', 'Beach-Jellies': 'summer',
                   'Town-Fair': 'fall', 'Town-Halloween': 'fall', 'Forest-IceFestival': 'winter', 'Town-Christmas': 'winter',
                   'Beach-NightMarket': 'winter', 'FishingGame': 'spring'}


def variants(md, textures_dir, notes):
    """[(suffix, {sheet index: Image})]: seasonal maps -> the four seasons, else the as-authored sheets only."""
    base = {i: s['im'] for i, s in enumerate(md['sheets'])}
    outdoors = 'Outdoors' in md['mapProps'] and md['name'] not in ('Desert', 'Desert-Festival')   # GameLocation.updateSeasonalTileSheets
    if not outdoors or md['name'].startswith('Island_'):   # IslandLocation.updateSeasonalTileSheets is empty
        out = [('', base)]
        if md['name'] == 'Sunroom':   # MakeMapModifications: its own sheet in rain and after dark
            wet = _find_png(textures_dir, 'Maps/CarolineGreenhouseTiles_rainy')
            out.append(('_rainy', {i: picture(wet) if s['src'].endswith('CarolineGreenhouseTiles') else s['im'] for i, s in enumerate(md['sheets'])}))
        return out
    out = []
    only = FESTIVAL_SEASON.get(md['name'].rstrip('2'))
    for season in SEASONS if not only else (only,):
        ims = {}
        for i, s in enumerate(md['sheets']):
            src = seasonal_name(s['src'], season)
            png = _find_png(textures_dir, src) if src != s['src'] else s['png']
            if not png:
                notes.append(f'{md["name"]}: {src} missing, {season} keeps {s["src"]} (as the game does)')
            ims[i] = picture(png) if png and png != s['png'] else s['im']
        out.append((f'_{season}', ims))
    return out


# MineShaft.loadLevel mapImageSource values (= unpack_maps.py MINE_THEMES); "mine" is
# the as-authored sheet of every Maps/Mines/<n>.
MINE_THEMES = ('mine', 'mine_dark', 'mine_frost', 'mine_frost_dark', 'mine_lava', 'mine_lava_dark', 'mine_slime',
               'mine_quarryshaft', 'mine_dangerous', 'mine_dark_dangerous', 'mine_frost_dangerous',
               'mine_frost_dark_dangerous', 'mine_lava_dangerous', 'mine_lava_dark_dangerous', 'mine_slime_dangerous',
               'mine_desert', 'mine_desert_dark', 'mine_desert_dangerous', 'mine_desert_dark_dangerous', 'mine_dino')


def pack_mines(map_jsons, textures_dir, out_dir, sheet_prefix='assets/', notes=None):
    """Mine levels share one atlas per theme: types = every cell of the "mine" sheet (identity order, acols =
    sheet width), so any theme swaps in with eng_map_set_atlas and every runtime tile (ladder 173, shaft 174,
    elevator 48, chest 195/179, level-120 315-317/299-301, ...) is present.
    Writes mines_<n>.smp (from Mines_<n>.map.json) + mines_<theme>_t.stx[i]; each .smp names mines_mine_t."""
    notes = [] if notes is None else notes
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    mds = [load_map(mj, textures_dir) for mj in map_jsons]
    if not mds:
        return []
    for md in mds:
        if [s['id'] for s in md['sheets']] != ['mine'] or md['sheets'][0]['w'] != mds[0]['sheets'][0]['w']:
            raise ValueError(f'{md["name"]}: mine level must use exactly one "mine" sheet')
    ts, sw = mds[0]['ts'], mds[0]['sheets'][0]['w']
    ims = {}
    for t in MINE_THEMES:
        png = _find_png(textures_dir, f'Maps/Mines/{t}')
        if not png:
            raise FileNotFoundError(f'mine theme sheet {t} not in {textures_dir}')
        ims[t] = picture(png)
    rows = max(im.height // ts for im in ims.values())
    types = [(0, i) for i in range(sw * rows)]
    written = []
    for t, im in ims.items():
        files, nm = write_atlas(paint_atlas(mds[0], types, sw, {0: im}, notes, f'mines theme {t}'), out_dir, f'mines_{t}_t')
        written += files
        if t == 'mine':
            ref = nm
    for md in mds:
        used = set(used_types(md, runtime=False))
        assert used <= set(types), f'{md["name"]}: tile outside the mine sheet'
        p = out_dir / (md['name'].lower() + '.smp')
        write_smp(md, types, sw, sheet_prefix + ref, p)
        written.append(p)
    return written


def pack_map(map_json, textures_dir, out_smp, sheet_prefix='assets/', notes=None):
    notes = [] if notes is None else notes
    md = load_map(map_json, textures_dir)
    load_lights(md)
    add_overrides(md, Path(map_json).parent, textures_dir)
    out_smp = Path(out_smp)
    out_smp.parent.mkdir(parents=True, exist_ok=True)
    types = used_types(md)
    acols = atlas_cols(md, len(types))
    written, ref = [], None
    authored = [s['src'] for s in md['sheets']]
    for suffix, ims in variants(md, textures_dir, notes):
        files, nm = write_atlas(paint_atlas(md, types, acols, ims, notes, md['name'] + suffix), out_smp.parent,
                                f'{out_smp.stem}{suffix}_t')
        written += files
        season = suffix[1:]
        if ref is None and (not suffix or md['name'].rstrip('2') in FESTIVAL_SEASON or [seasonal_name(a, season) for a in authored] == authored):
            ref = nm
    if ref is None:   # as-authored sheets match no season name (mixed prefixes): ship them as-is too
        files, ref = write_atlas(paint_atlas(md, types, acols, {i: s['im'] for i, s in enumerate(md['sheets'])}, notes),
                                 out_smp.parent, f'{out_smp.stem}_t')
        written += files
    write_smp(md, types, acols, sheet_prefix + ref, out_smp)
    return [out_smp] + written


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) not in (3, 5):
        sys.exit(__doc__)
    notes = []
    for p in pack_map(a[0], a[1], a[2], a[4] if len(a) == 5 else 'assets/', notes):
        print(p)
    print('\n'.join(notes), file=sys.stderr)
