#!/usr/bin/env python3
"""What fishing and crab pots draw, cut from the staging sheets (rects x,y wxh; the places are FA_* in
src/game/fishing/fishing.h, keep both in step). Three kinds of file, so that each has at most 256 colours and none is lost:

assets/fishing.stx, 256x178
  Cursors.png 652,1685 52x157 minigame bubble   -> (128,0)    682,2078 9x9 bar pieces     -> (218,0)
              257,1990 5x10 reel                -> (227,0)    395,497 3x8 "!"             -> (232,0)
              (white texel)                     -> (236,0)    638,1865 20x24 treasure     -> (218,10)
              141,465 20x24 crab bubble         -> (218,58)   228,408 16x16 "???"         -> (233,106)
              64,1920 128x32 chest frames       -> (0,0)      31,1870 73x49 caught bubble -> (48,64)
              612,1913 74x30 HIT                -> (48,113)   614,1840 40x20 fish icons   -> (0,133)
              545,1921 53x19 MAX                -> (48,143)   193,1868 47x12 cast meter   -> (0,153)
  Cursors_1_6.png 256,51 20x24 golden treasure  -> (218,34)   227,6 29x24 sonar           -> (218,82)
              240,31 15x38 challenge frame      -> (218,106)  217,205 38x19 challenge fish -> (180,0)
              256,75 128x32 golden chest        -> (0,32)
  ControllerMaps.png 681,0 96x138 (drawn at 2x, so halved) the first catch's how-to -> (0,64)
  springobjects.png sprites 709-714 (crab pot)  -> (48,162)
assets/fishbar.stx, 38x150: Cursors.png 644,1999 the bar's frame
assets/bobber0.stx .. bobber4.stx, 128x32: the rows of TileSheets/bobbers.png

usage: recut_fish.py [staging_dir] [assets_dir]
"""
import sys
from pathlib import Path
from PIL import Image
from pack_texture import encode
from recut_items import blank_button, psp_button

W, H = 256, 178
CURSORS = [((652, 1685, 52, 157), (128, 0)), ((682, 2078, 9, 9), (218, 0)), ((257, 1990, 5, 10), (227, 0)),
           ((395, 497, 3, 8), (232, 0)), ((638, 1865, 20, 24), (218, 10)), ((141, 465, 20, 24), (218, 58)),
           ((228, 408, 16, 16), (233, 106)), ((64, 1920, 128, 32), (0, 0)), ((31, 1870, 73, 49), (48, 64)),
           ((612, 1913, 74, 30), (48, 113)), ((614, 1840, 40, 20), (0, 133)), ((545, 1921, 53, 19), (48, 143)),
           ((193, 1868, 47, 12), (0, 153))]
CURSORS16 = [((256, 51, 20, 24), (218, 34)), ((227, 6, 29, 24), (218, 82)), ((240, 31, 15, 38), (218, 106)),
             ((217, 205, 38, 19), (180, 0)), ((256, 75, 128, 32), (0, 32))]


def sprite_box(i, w=384):   # 16x16 cells of springobjects (24 per row)
    per = w // 16
    return (i % per * 16, i // per * 16, 16, 16)


def paste(dst, src, box, at):
    x, y, w, h = box
    dst.paste(src.crop((x, y, x + w, y + h)), at)


def build(stg):   # {name: image}
    stg = Path(stg)
    need = {'cursors': stg / 'textures/Cursors.png', 'c16': stg / 'art/LooseSprites/Cursors_1_6.png',
            'objs': stg / 'textures/springobjects.png', 'bob': stg / 'art/TileSheets/bobbers.png',
            'pad': stg / 'art/LooseSprites/ControllerMaps.png'}
    cur, c16, objs, bob, pad = (Image.open(p).convert('RGBA') for p in need.values())
    im = Image.new('RGBA', (W, H))
    for box, at in CURSORS:
        paste(im, cur, box, at)
    for box, at in CURSORS16:
        paste(im, c16, box, at)
    pad = pad.crop((681, 0, 777, 138))
    for y in (33, 73):
        blank_button(pad, (20, y - 7, 34, y + 7))
    pad = pad.resize((48, 69), Image.BOX)
    for y in (16, 36):
        psp_button(pad, 13, y, 'square')               # X uses the tool on the original's pad, square here
    im.paste(pad, (0, 64))
    for k, i in enumerate(range(709, 715)):
        paste(im, objs, sprite_box(i, objs.width), (48 + k * 16, 162))
    im.putpixel((236, 0), (255, 255, 255, 255))
    return {'fishing': im, 'fishbar': cur.crop((644, 1999, 682, 2149)),
            **{f'bobber{k}': bob.crop((0, k * 32, 128, k * 32 + 32)) for k in range(5)}}


def main(stg, out):
    ims = build(stg)
    files = []
    for name, im in ims.items():
        b, note = encode(im)
        p = Path(out) / f'{name}.stx'
        p.write_bytes(b)
        print(f'{name}.stx: {note}')
        files.append(p)
    return files


if __name__ == '__main__':
    assert sprite_box(710) == (224, 464, 16, 16) and sprite_box(28) == (64, 16, 16, 16)
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    main(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')
