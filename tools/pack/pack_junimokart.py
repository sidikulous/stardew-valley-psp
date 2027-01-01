#!/usr/bin/env python3
"""Junimo Kart (src/game/minigames/junimokart.c) -> assets/jk_*.stx: Minigames/MineCart cut into the pieces one theme or screen uses, so that a level
holds only its own. CUT is the same table as PART in junimokart.c: the C code draws with the sheet's own coordinates.
jk_bits (96 x 32): the junimo of Cursors (294, 1432, 64, 16) and, under it, the sparkle of animations (0, 704, 384, 64) at a quarter.
usage: pack_junimokart.py [staging_dir] [assets_dir]
"""
import os, sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pack_texture import encode   # noqa: E402

CUT = {   # x, y, w, h
    'jk_main': (0, 0, 256, 288), 'jk_huts': (256, 0, 64, 228), 'jk_slime': (160, 176, 96, 224), 'jk_whale': (0, 288, 256, 224), 'jk_ice': (320, 135, 96, 149),
    'jk_sea': (320, 0, 192, 135), 'jk_moss': (416, 69, 96, 162), 'jk_dusk': (320, 231, 192, 169), 'jk_title': (256, 347, 256, 165),
    'jk_map1': (0, 512, 256, 224), 'jk_map2': (256, 512, 256, 224), 'jk_glow1': (0, 736, 96, 164), 'jk_glow2': (416, 736, 96, 149),
    'jk_shroom': (288, 736, 128, 112), 'jk_decor': (96, 848, 224, 48),
}


def pack(staging, assets):
    stg, out = Path(staging), Path(assets)
    im = Image.open(stg / 'art/Minigames/MineCart.png').convert('RGBA')
    done = []

    def put(name, piece):
        b, note = encode(piece)
        (out / f'{name}.stx').write_bytes(b)
        done.append(f'{name}.stx')
        if '-v' in sys.argv:
            print(name, piece.size, len(b), note)

    for name, (x, y, w, h) in CUT.items():
        put(name, im.crop((x, y, x + w, y + h)))
    bits = Image.new('RGBA', (96, 32))
    bits.paste(Image.open(stg / 'textures/Cursors.png').convert('RGBA').crop((294, 1432, 358, 1448)), (0, 0))
    bits.paste(Image.open(stg / 'art/TileSheets/animations.png').convert('RGBA').crop((0, 704, 384, 768)).resize((96, 16), Image.Resampling.NEAREST), (0, 16))
    put('jk_bits', bits)
    return done


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if x != '-v']
    print(pack(*(a + ['tools/staging', 'assets'][len(a):])))
