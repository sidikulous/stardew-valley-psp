#!/usr/bin/env python3
"""The farmer's looks (FarmerRenderer.cs): look.bin and the sheets it is drawn from.
  farmer_base_bald, farmer_girl_base, farmer_girl_base_bald, accessories -> <name>.stx[i] as they are
  pants_<sprite><m|f>.stx  one pants style of one body, 126 frames re-laid as 12 columns x 11 rows (192x352):
                           frame f at (f % 6 * 16 + (f / 6 >= 11 ? 96 : 0), f / 6 % 11 * 32)
  shirts_<row>.stx         16 shirts a row (256x32): 8x32 each, facings down/right/left/up; their dyed layers at x + 128
  hats_<row>.stx           12 hats a row (240x80)
look.bin (little endian, colours r g b a):
  'LOOK' u16 nskins, nshoes, nhair, nshirts, npants
  src[12]   the colours FarmerRenderer swaps (base sheet pixels 256-258 sleeves, 260-262 skin, 268-271 shoes, 276-277 eyes)
  sick[3]   pixels 260-262 of the second row
  skins[n][3], shoes[n][4]
  hair:   s16 id, u8 sheet2, tilex, tiley, unique_left, bald, 0, s16 covered
  shirts: u16 id (ids.py: numeric as it is, else 0x8000 + k over the sorted keys), s16 sprite, u8 flags (1 sleeves 2 choose 4 dye 8 prismatic),
          0,0,0, colour, sleeve[3], dyed sleeve[3] (ApplySleeveColor: rows 4, 3, 2 of the shirt)
  pants:  u16 id, s16 sprite, u8 flags, 0,0,0, colour          (shirts and pants in data order: the order the creation screen steps through)
usage: pack_look.py [staging_dir] [assets_dir]"""
import json, struct, sys
from pathlib import Path
from PIL import Image
from pack_texture import encode, pack_texture

NAMED = {'White': (255, 255, 255)}
SRC = (256, 257, 258, 260, 261, 262, 268, 269, 270, 271, 276, 277)


def pack(stg, out):
    stg, out = Path(stg), Path(out)
    d = stg / 'art/Characters/Farmer'
    written = []
    for n in ('farmer_base_bald', 'farmer_girl_base', 'farmer_girl_base_bald', 'accessories'):
        written += pack_texture(d / f'{n}.png', out, None)

    def put(name, im):
        (out / name).write_bytes(encode(im)[0])
        written.append(out / name)

    load = lambda n: Image.open(d / f'{n}.png').convert('RGBA')
    pants, shirts, hats = load('pants'), load('shirts'), load('hats')
    data = lambda n: json.loads((stg / f'data/Data/{n}.json').read_text(encoding='utf-8'))
    P, S = data('Pants'), data('Shirts')
    assert not any(v['Texture'] for v in [*P.values(), *S.values()])
    for sp in sorted({v['SpriteIndex'] for v in P.values()}):
        for g in range(2):
            im = Image.new('RGBA', (192, 352))
            x, y = sp % 10 * 192 + g * 96, sp // 10 * 688
            im.paste(pants.crop((x, y, x + 96, y + 352)), (0, 0))
            im.paste(pants.crop((x, y + 352, x + 96, y + 672)), (96, 0))
            put(f'pants_{sp}{"mf"[g]}.stx', im)
    for r in range(shirts.height // 32):
        put(f'shirts_{r}.stx', shirts.crop((0, r * 32, 256, r * 32 + 32)))
    for r in range(hats.height // 80):
        put(f'hats_{r}.stx', hats.crop((0, r * 80, 240, r * 80 + 80)))

    base, skin, shoe = load('farmer_base'), load('skinColors'), load('shoeColors')
    hair = {int(k): v.split('/') for k, v in data('HairData').items()}
    for n in ('farmer_base_bald', 'farmer_girl_base', 'farmer_girl_base_bald'):
        im = load(n)
        assert all(im.getpixel((x, 0)) == base.getpixel((x, 0)) for x in SRC), n
    assert len({base.getpixel((x, 0)) for x in SRC}) == len(SRC)
    b = b'LOOK' + struct.pack('<5H', skin.height, shoe.height, len(hair), len(S), len(P))
    b += b''.join(bytes(base.getpixel((x, 0))) for x in SRC) + b''.join(bytes(base.getpixel((x, 1))) for x in (260, 261, 262))
    b += b''.join(bytes(skin.getpixel((x, y))) for y in range(skin.height) for x in range(3))
    b += b''.join(bytes(shoe.getpixel((x, y))) for y in range(shoe.height) for x in range(4))
    for k, v in hair.items():
        assert v[0] in ('hairstyles', 'hairstyles2')
        b += struct.pack('<h6Bh', k, v[0] == 'hairstyles2', int(v[1]), int(v[2]), v[3] == 'true', v[5] == 'true', 0, int(v[4]))

    def colour(s):
        if not s:
            return bytes((255, 255, 255, 255))
        return bytes((*(NAMED[s] if s in NAMED else map(int, s.split())), 255))

    def ids(t):
        strs = sorted(k for k in t if not k.isdigit())
        return {k: int(k) if k.isdigit() else 0x8000 + strs.index(k) for k in t}
    si, pi = ids(S), ids(P)
    for k, v in S.items():
        x, y = v['SpriteIndex'] * 8 % 128, v['SpriteIndex'] * 8 // 128 * 32
        fl = v['HasSleeves'] | v['CanChooseDuringCharacterCustomization'] << 1 | v['CanBeDyed'] << 2 | v['IsPrismatic'] << 3
        b += struct.pack('<Hh4B', si[k], v['SpriteIndex'], fl, 0, 0, 0) + colour(v['DefaultColor'])
        b += b''.join(bytes(shirts.getpixel((x + dx, y + dy))) for dx in (0, 128) for dy in (4, 3, 2))
    for k, v in P.items():
        fl = v['CanChooseDuringCharacterCustomization'] << 1 | v['CanBeDyed'] << 2 | v['IsPrismatic'] << 3
        b += struct.pack('<Hh4B', pi[k], v['SpriteIndex'], fl, 0, 0, 0) + colour(v['DefaultColor'])
    (out / 'look.bin').write_bytes(b)
    return written + [out / 'look.bin']


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    w = pack(sys.argv[1] if len(sys.argv) > 1 else root / 'tools/staging', sys.argv[2] if len(sys.argv) > 2 else root / 'assets')
    print(len(w), 'files', sum(p.stat().st_size for p in w), 'bytes')
