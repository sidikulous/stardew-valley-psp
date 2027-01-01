#!/usr/bin/env python3
"""Runs every gameplay-data packer over staging/data/ (written by tools/unpack/unpack.py) into out_dir:

  objects.bin + objects.ids.json   pack_objects.py   (Data/Objects)
  tags.bin, items.bin, itemtext.bin pack_items.py    (BigCraftables, Weapons, Boots, Hats, Furniture, Tools, tags)
  shops.bin                        pack_shops.py     (Data/Shops)
  garbage.bin                      pack_garbage.py   (Data/GarbageCans)
  recipes.bin                      pack_recipes.py   (Data/CraftingRecipes + Data/CookingRecipes)
  machines.bin                     pack_machines.py  (Data/Machines)

Also writes staging/gsq_corpus.txt: every distinct game state query string found in the packed data (one per
line, data order), which the gsq selftest (src/game/core/gsq.c, SDWV_GSQ_TEST) validates against the C evaluator so a
data update that introduces an unsupported query fails on the host instead of silently evaluating false on the PSP.

usage: pack_data.py staging_dir out_dir    (or `written += pack_data.main(staging, out)` from pack_all.py: returns
the written asset paths. It packs objects.bin itself, so pack_all's separate pack_objects call can go.)
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Db                       # noqa: E402
from pack_objects import pack_objects    # noqa: E402
from pack_items import pack_items        # noqa: E402

# Data files whose *Condition fields are game state queries the PSP evaluates (via gsq.c).
CORPUS_FILES = ['Shops', 'Machines', 'Locations', 'LocationContexts', 'Objects', 'Tools', 'Buildings',
                'FarmAnimals', 'Fences', 'Pets', 'Crops', 'FruitTrees', 'WildTrees', 'GarbageCans', 'FishPondData',
                'TriggerActions', 'WorldMap']   # TriggerActions: validated only (the mail/trigger packer is separate)


def gsq_corpus(db):
    seen, out = set(), []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, str) and k.endswith('Condition') and v.strip() and v not in seen:
                    seen.add(v)
                    out.append(v)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for f in CORPUS_FILES:
        walk(db.data('Data/' + f))
    return out


def main(staging, out):
    staging, out = os.path.abspath(staging), os.path.abspath(out)
    os.makedirs(out, exist_ok=True)
    db = Db(staging)
    d = os.path.join(staging, 'data')
    written = list(pack_objects(os.path.join(d, 'objects.json'), os.path.join(d, 'strings_objects.json'), out, db=db))
    written += pack_items(staging, out, db=db)
    from pack_shops import pack_shops
    from pack_garbage import pack_garbage
    from pack_recipes import pack_recipes
    from pack_machines import pack_machines
    written += pack_shops(db, out)
    written += pack_garbage(db, out)
    written += pack_recipes(db, out)
    written += pack_machines(db, out)
    corpus = gsq_corpus(db)
    for c in corpus:
        assert '\n' not in c, c
    with open(os.path.join(staging, 'gsq_corpus.txt'), 'w', encoding='utf-8') as f:
        f.write(''.join(c + '\n' for c in corpus))
    print(f'pack_data: gsq_corpus.txt {len(corpus)} conditions')
    return [Path(p) for p in written]


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
