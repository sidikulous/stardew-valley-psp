#!/usr/bin/env python3
"""Data/CraftingRecipes + Data/CookingRecipes -> recipes.bin, read by src/game/items/data_recipes.c.

Source format (CraftingRecipe constructor): '/'-separated
  crafting: ingredients / unused / outputs / bigCraftable bool / unlock / display name
  cooking:  ingredients / unused / outputs / unlock / display name
  ingredients: "<id> <count> ..." (id: item id, or a category number: ItemMatchesForCrafting compares
  item.Category.ToString(); -777 also matches the wild seed packs (O)495-498). outputs: "<id> [<count>] ...",
  produced count = the last pair's; ids are qualified as (BC) when bigCraftable, else ItemRegistry order.

recipes.bin "SRC1" (ids.py Bin frame):
  u16 ncrafting | u16 ncooking | then ncrafting + ncooking records, crafting first, each in data order
  (recipe id = record index):
    str  name                data key ("Wood Fence", "Fried Egg")
    u8   cooking
    u8   big_craftable       field 3 (crafting; bool.TryParse, false otherwise)
    u16  ningredients + {item_ref id (kind 0 for category ids), i32 category (INT_NULL unless the id is an
         integer literal), i32 count}
    u16  noutputs + item_ref each (resolved as the game creates them)
    i32  produced            numberProducedPerCraft
    str  unlock              raw unlock field ("default", "s Farming 2", "f Emily 3", "l 10", "null")
    u8   unlock_type         0 none/other, 1 default, 2 skill (TryParseLevelRequirement), 3 friendship ("f"),
                             4 level ("l", unused by the game code)
    i8   skill               skill number for type 2 (Farmer.getSkillNumberFromName), else -1
    str  npc                 type 3 NPC name, else null
    i32  value               type 2 min level / type 3 hearts / type 4 level, else -1
    str  display             field 5/4 with static tokens resolved, null when blank (then: the output's name)
    str  field1              the unused field, raw

usage: pack_recipes.py staging_dir out_dir
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db, INT_NULL   # noqa: E402

SKILLS = {'farming': 0, 'fishing': 1, 'foraging': 2, 'mining': 3, 'combat': 4, 'luck': 5}


def int_literal(s):
    try:
        v = int(s)
    except ValueError:
        return None
    return v if str(v) == s else None


def unlock(raw):
    a = raw.split(' ')
    k = a[0].lower()
    if raw == 'default':
        return 1, -1, None, -1
    if k in ('s',) + tuple(SKILLS):          # TryParseLevelRequirement
        i = 1 if k == 's' else 0
        sk = SKILLS.get(a[i].lower(), -1) if len(a) > i else -1
        lv = int_literal(a[i + 1]) if len(a) > i + 1 else None
        if sk >= 0 and lv is not None:
            return 2, sk, None, lv
    if a[0] == 'f' and len(a) > 2:
        return 3, -1, a[1], int(a[2])
    if a[0] == 'l' and len(a) > 1:
        return 4, -1, None, int(a[1])
    return 0, -1, None, -1


def pack_recipes(db, out_dir):
    craft, cook = db.data('Data/CraftingRecipes'), db.data('Data/CookingRecipes')
    b = Bin('SRC1')
    b.u16(len(craft)).u16(len(cook))
    for table, cooking in ((craft, False), (cook, True)):
        for name, raw in table.items():
            f = raw.split('/')
            big = not cooking and len(f) > 3 and f[3].strip().lower() == 'true'
            ui, di = (3, 4) if cooking else (4, 5)
            b.str(name).bool(cooking).bool(big)
            ing = f[0].split()
            pairs = [(ing[i], int(ing[i + 1]) if i + 1 < len(ing) else 1) for i in range(0, len(ing), 2)]
            b.u16(len(pairs))
            for iid, n in pairs:
                cat = int_literal(iid)
                if cat is not None and cat < 0:
                    b.str(iid).u8(0).u16(0)
                else:
                    assert db.resolve(iid), (name, iid)
                    b.item_ref(iid, db)
                b.i32(INT_NULL if cat is None else cat).i32(n)
            outs = f[2].split()
            ids = outs[0::2]
            produced = 1
            for i in range(0, len(outs), 2):
                produced = int(outs[i + 1]) if i + 1 < len(outs) else 1
            b.u16(len(ids))
            for o in ids:
                q = '(BC)' + o if big and not o.startswith('(') else o
                b.item_ref(q, db)
                assert db.resolve(q), (name, q)
            b.i32(produced)
            u = f[ui] if len(f) > ui else ''
            t, sk, npc, val = unlock(u)
            b.str(u).u8(t).i8(sk).str(npc).i32(val)
            d = f[di] if len(f) > di else ''
            b.str(db.text(d) if d.strip() else None).str(f[1] if len(f) > 1 else None)
    data = b.bytes()
    with open(os.path.join(out_dir, 'recipes.bin'), 'wb') as fp:
        fp.write(data)
    print(f'pack_recipes: {len(craft)} crafting + {len(cook)} cooking, recipes.bin {len(data)} B')
    return [Path(out_dir) / 'recipes.bin']


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    pack_recipes(Db(sys.argv[1]), sys.argv[2])
