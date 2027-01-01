"""The Volcano Dungeon (VolcanoDungeon.cs builds each floor from pixels and set pieces; src/game/combat/volcano_gen.c).
  maps/volcano/VolcanoTemplate.map.json      -> volcano.smp: an empty 64x64 floor whose tile types are the whole "dungeon" sheet in order,
                                                then "dungeonW" (lava, with Water), "dungeonP" (cooled lava and the bridge, passable) and
                                                "vpiece" (the tiles of the well and the shop) + volcano_t.stx
                                                volcano_lava.stx: the moving lava (10 frames of 16x32, two kinds), at x 160 the 4x4 cooled tiles, at x 240 a
                                                white spot
  maptex/Layouts.png + the set pieces        -> volcano.bin:
     "VOLC" u16 nlayouts, npieces | nlayouts x 2048 bytes: 64x64 palette numbers, two a byte, low half first, row by row
     pieces 3, 4, 8, 16, 32, well, shop: u16 w, h, nlayers, nchance | u16 layer ids (0 Back 1 Buildings 2 Front 3 AlwaysFront 4 Paths)
       in the map's order | per layer u16[w*h], 0xFFFF empty | nchance x {u16 x, y, permille} (the Paths tiles' Chance)
"""
import struct
from pathlib import Path
from PIL import Image
from pack_map import load_map, paint_atlas, write_atlas, write_smp

PALETTE = [(0, 0, 0), (255, 255, 255), (0, 0, 255), (255, 255, 0), (0, 255, 255), (128, 128, 128), (255, 0, 0), (0, 255, 0)]
STONE = (1, 2, 3, 17, 18, 19, 528, 544, 560, 545, 561, 564, 565, 555, 571)     # GenerateLevel's "Type" "Stone"
PASSABLE = [x + y * 16 for y in range(16, 20) for x in range(5)] + [r + c for r in (189, 205, 221) for c in range(3)]
PIECES = ('Volcano_SetPieces_3', 'Volcano_SetPieces_4', 'Volcano_SetPieces_8', 'Volcano_SetPieces_16', 'Volcano_SetPieces_32',
          'Volcano_Well', 'Volcano_DwarfShop')
LAYERS = ('Back', 'Buildings', 'Front', 'AlwaysFront', 'Paths')
SIZE = 64


def pack_box(stg, out):
    """art/Maps/MenuTilesUncolored -> forgebox.stx: drawDialogueBox's frame as 3x3 cells of 8, its inside at x 24 (16x16)"""
    p = Path(stg) / 'art/Maps/MenuTilesUncolored.png'
    im, box = Image.open(p).convert('RGBA'), Image.new('RGBA', (64, 32))
    im = im.crop((0, 0, 256, 256)).resize((64, 64), Image.NEAREST)
    at = [[(0, 0), (32, 0), (48, 0)], [(0, 32), None, (48, 32)], [(0, 48), (32, 48), (48, 48)]]
    for y in range(3):
        for x in range(3):
            if at[y][x]:
                u, v = at[y][x][0] + (4, 0, 4)[x], at[y][x][1] + (4, 0, 4)[y]
                box.paste(im.crop((u, v, u + 8, v + 8)), (x * 8, y * 8))
    box.paste(im.crop((16, 32, 32, 48)), (24, 0))
    return write_atlas(box, Path(out), 'forgebox')[0]


def pack(stg, out):
    boxes = pack_box(stg, out)
    src, dirs = Path(stg) / 'maps/volcano', [Path(stg) / 'maptex', Path(stg) / 'textures']
    out = Path(out)
    md = load_map(src / 'VolcanoTemplate.map.json', dirs)
    base = md['sheets'][0]
    assert base['id'] == 'dungeon' and base['w'] == 16
    idx = {k: dict(v) for k, v in base['idx'].items()}
    for i in STONE:
        idx.setdefault(i, {})['Type'] = 'Stone'
    well = load_map(src / 'Volcano_Well.map.json', dirs)
    shop = load_map(src / 'Volcano_DwarfShop.map.json', dirs)
    back = {c[1] for L in well['layers'] if L['id'] == 'Back' for c in L['cells'] if c}
    used = sorted({c[1] for m in (well, shop) for L in m['layers'] for c in L['cells'] if c})
    # every Back cell of the well but the stones left of it is a WaterSource; the sheet's own Water is on 142 (110 is the shop's wall)
    pidx = {i: {'WaterSource': 'T', **({'Water': 'T'} if i == 142 else {})} for i in back if i != 188}
    n = base['w'] * base['h']
    md['sheets'] = [dict(base, idx=idx), dict(base, id='dungeonW', idx={4: {'Water': 'T'}}),
                    dict(base, id='dungeonP', idx={i: {'Passable': 'T'} for i in PASSABLE}), dict(base, id='vpiece', idx=pidx)]
    md['w'] = md['h'] = SIZE
    md['layers'] = [dict(id=l, group=g, sort=0, visible=True, cells=[None] * (SIZE * SIZE), anims={}, props={})
                    for g, l in enumerate(LAYERS[:4])]
    md['mapProps'] = {k: v for k, v in md['mapProps'].items() if k not in ('Warp', 'NPCWarp')}
    types = [(0, i) for i in range(n)] + [(1, 4)] + [(2, i) for i in PASSABLE] + [(3, i) for i in used]
    notes = []
    files, ref = write_atlas(paint_atlas(md, types, 32, {i: base['im'] for i in range(4)}, notes), out, 'volcano_t')
    lava = Image.new('RGBA', (256, 64))
    lava.paste(base['im'].crop((0, 320, 160, 384)), (0, 0))
    lava.paste(base['im'].crop((80, 256, 144, 320)), (160, 0))
    lava.paste((255, 255, 255, 255), (240, 0, 248, 8))
    files += write_atlas(lava, out, 'volcano_lava')[0]
    write_smp(md, types, 32, 'assets/' + ref, out / 'volcano.smp')

    im = Image.open(Path(stg) / 'maptex/Layouts.png').convert('RGB')
    cols, lays = im.width // SIZE, []
    for i in range(cols * (im.height // SIZE)):
        x, y = i % cols * SIZE, i // cols * SIZE
        px = [PALETTE.index(p) for p in im.crop((x, y, x + SIZE, y + SIZE)).getdata()]
        lays.append(px)
    while lays and not any(lays[-1]):
        lays.pop()
    b = bytearray(b'VOLC' + struct.pack('<2H', len(lays), len(PIECES)))
    for px in lays:
        b += bytes(px[k] | px[k + 1] << 4 for k in range(0, SIZE * SIZE, 2))
    for name in PIECES:
        m = load_map(src / f'{name}.map.json', dirs)
        chance = []
        for L in m['layers']:
            for c, p in L['props'].items():
                if 'Chance' in p:
                    chance.append((c % m['w'], c // m['w'], round(float(p['Chance']) * 1000)))
        b += struct.pack('<4H', m['w'], m['h'], len(m['layers']), len(chance))
        b += struct.pack(f'<{len(m["layers"])}H', *(LAYERS.index(L['id']) for L in m['layers']))
        for L in m['layers']:
            v = [0xFFFF if c is None else c[1] for c in L['cells']]
            for c, (iv, fr) in L['anims'].items():
                assert len(fr) == 1          # one frame at 250 ms: it stands still
                v[c] = fr[0][1]
            b += struct.pack(f'<{len(v)}H', *v)
        for c in chance:
            b += struct.pack('<3H', *c)
    (out / 'volcano.bin').write_bytes(b)
    return boxes + files + [out / 'volcano.smp', out / 'volcano.bin']


if __name__ == '__main__':
    import sys
    for p in pack(sys.argv[1], sys.argv[2]):
        print(p, p.stat().st_size)
