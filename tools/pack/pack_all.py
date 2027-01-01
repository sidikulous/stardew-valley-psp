#!/usr/bin/env python3
"""Pack tools/staging/ -> assets/.   usage: pack_all.py [staging_dir] [assets_dir] [--formats]
  --formats: only textures, maps, mines and crops, for the synthetic staging of test/run.sh
  textures/<n>.png (+<n>.meta.json) -> <n>.stx | <n>.p<r>_<c>.stx + <n>.stxi
  maps/<N>.map.json                 -> <n>.smp (SMP2) + atlas, n=lower(N): <n>_t.stx[i], or <n>_<season>_t.stx[i]
                                       for seasonal (Outdoors) maps; sheets from maptex/ (unpack_maps.py) then textures/
  maps/Mines_<k>.map.json           -> mines_<k>.smp sharing mines_<theme>_t.stx[i] (pack_map.pack_mines)
  data/crops.json (+objects.json)   -> crops.bin (+crops.ids.json)
  data/Data, data/Strings           -> objects/items/tags/itemtext/shops/recipes/machines.bin (pack_data.py), locations.bin, mail.bin, strings.bin
  pants.png, weapons.png+weapons.json -> pants0.stx, scythe.stx (recut.py)
"""
import sys
from pathlib import Path
from pack_texture import pack_texture
from pack_map import pack_map, pack_mines
from pack_crops import pack_crops
import pack_monsters
import pack_data, pack_locations, pack_mail, pack_strings, pack_fish, pack_npc, pack_events, pack_look, pack_bundles, pack_buildings, pack_animals, pack_menu, pack_extras, pack_family, pack_tank, pack_junimokart, pack_volcano, pack_trinkets, pack_event_art, pack_movies, pack_fishpond, pack_summit, pack_tailor
from pack_font import pack_font
from recut import recut
from recut_items import recut_items
import recut_fish
import recut_placed

ROOT = Path(__file__).resolve().parents[2]
MODULES = (pack_locations, pack_mail, pack_strings, pack_fish, pack_npc, pack_events, pack_look, pack_bundles, pack_buildings, pack_animals, pack_menu, pack_extras, pack_family, pack_tank, pack_junimokart, pack_volcano,
           pack_trinkets, pack_event_art, pack_movies, pack_fishpond, pack_summit, pack_tailor)


def parts(stg, out, formats=False):
    """[(name, what writes its files into out and returns them)], in the order in which they have to run"""
    todo = []
    for png in sorted((stg / 'textures').glob('*.png')):
        if png.name in ('smallfont.png', 'dialoguefont.png', 'pants.png', 'shirts.png'):
            continue   # pack_font writes the pre-shrunk smallfont.stx; pack_look the clothes, by style
        todo.append((png.name, lambda png=png: pack_texture(png, out, png.with_name(png.name.removesuffix('.png') + '.meta.json'))))
    mines, mapdirs = [], [stg / 'maptex', stg / 'textures']
    for mj in sorted((stg / 'maps').glob('*.map.json')):
        if mj.name.startswith('Mines_'):
            mines.append(mj)
        else:
            todo.append((mj.name, lambda mj=mj: noted(pack_map, mj, mapdirs, out / (mj.name.removesuffix('.map.json').lower() + '.smp'))))
    todo.append(('mines', lambda: noted(pack_mines, mines, mapdirs, out)))
    todo.append(('crops', lambda: pack_crops(stg / 'data/crops.json', stg / 'data/objects.json', out)))
    if formats: return todo
    todo.append(('data', lambda: pack_data.main(stg, out)))   # objects, items, tags, texts, shops, recipes, machines
    for m in MODULES:
        todo.append((m.__name__, lambda m=m: m.pack(stg, out)))
    return todo + [('monsters', lambda: pack_monsters.main(stg, out)),
                   ('smallfont', lambda: pack_font(stg, out)), ('dialoguefont', lambda: pack_font(stg, out, 'dialoguefont', None)),
                   ('recut', lambda: recut(stg, out)), ('recut_items', lambda: recut_items(stg, out)),
                   ('recut_fish', lambda: recut_fish.main(stg, out)), ('recut_placed', lambda: recut_placed.recut(stg, out))]


def noted(pack, *args):
    notes = []
    written = pack(*args, notes=notes)
    for n in notes: print('[pack_map]', n, file=sys.stderr)
    return written


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--formats']
    stg = Path(args[0]) if args else ROOT / 'tools/staging'
    out = Path(args[1]) if len(args) > 1 else ROOT / 'assets'
    print(f'{sum(len(p() or ()) for _, p in parts(stg, out, "--formats" in sys.argv))} files -> {out}')
