#!/usr/bin/env python3
"""Trinkets and mannequins (src/game/items/trinket.c, mannequin.c): trinkets.bin and the sheets only they use.

trinkets.bin "TRK1" (ids.py Bin frame):
  u16 n Data/Trinkets, data order: str key, str DisplayName key, str Description key (both "File:Key", read at run time so
    every language works), str texture path, i16 SheetIndex, u8 DropsNaturally, u8 CanBeReforged,
    str CustomFields.IgnoreLocations, str CustomFields.IgnoreMonsters (null when missing)
  u16 n Data/Mannequins, data order: str key, str DisplayName key, str Description key, str texture path, i16 SheetIndex,
    u8 DisplaysClothingAsMale, u8 Cursed,
    10 colours r g b a of the FarmerTexture: 256-258 (sleeves) and 268-271 (shoes) of its first row, 260-262 of its third
  u16 n shoeColors rows of 4 colours
companions.stx (TileSheets/companions), Mannequins.stx (TileSheets/Mannequins)
mannequin_<k>.stx  what FarmerRenderer shows of the k-th FarmerTexture with skin -12345 (skin and eyes gone): frames 0, 6, 12, each
                   with its arms beside it, 16x32 cells
usage: pack_trinkets.py [staging_dir] [assets_dir]"""
import os, re, sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db   # noqa: E402
from pack_texture import encode, pack_texture   # noqa: E402


def key(text):
    """[LocalizedText Strings\\File:Key] -> File:Key"""
    m = re.fullmatch(r'\[LocalizedText Strings\\(.+)\]', text)
    assert m, text
    return m[1]


def path(tex):
    return tex.replace('\\', '/')


def pack(stg, out):
    stg, out = Path(stg), Path(out)
    db, b, written = Db(stg), Bin('TRK1'), []
    tr, mq = db.data('Data/Trinkets'), db.data('Data/Mannequins')
    b.u16(len(tr))
    for k, t in tr.items():
        f = t.get('CustomFields') or {}
        b.str(k).str(key(t['DisplayName'])).str(key(t['Description'])).str(path(t['Texture'])).i16(t['SheetIndex'])
        b.bool(t['DropsNaturally']).bool(t['CanBeReforged']).str(f.get('IgnoreLocations')).str(f.get('IgnoreMonsters'))
        assert set(f) <= {'IgnoreLocations', 'IgnoreMonsters'}, (k, f)
    rgba = lambda c: b.b.extend(c)
    b.u16(len(mq))
    for i, (k, m) in enumerate(mq.items()):
        im = Image.open(stg / 'art' / (path(m['FarmerTexture']) + '.png')).convert('RGBA')
        b.str(k).str(key(m['DisplayName'])).str(key(m['Description'])).str(path(m['Texture'])).i16(m['SheetIndex'])
        b.bool(m['DisplaysClothingAsMale']).bool(m['Cursed'])
        keep = [im.getpixel((x, 0)) for x in (256, 257, 258, 268, 269, 270, 271)]
        for c in keep + [im.getpixel((x, 2)) for x in (260, 261, 262)]:
            rgba(c)
        gone = {im.getpixel((x, 0)) for x in (260, 261, 262)}
        cut = Image.new('RGBA', (96, 32))
        for j, fr in enumerate((0, 6, 12)):
            x, y = fr % 6 * 16, fr // 6 * 32
            cut.paste(im.crop((x, y, x + 16, y + 32)), (j * 32, 0))
            cut.paste(im.crop((x + 96, y, x + 112, y + 32)), (j * 32 + 16, 0))
        assert cut.getbbox(), k
        cut.putdata([(0, 0, 0, 0) if c in gone or not c[3] else c for c in cut.getdata()])
        (out / f'mannequin_{i}.stx').write_bytes(encode(cut)[0])
        written.append(out / f'mannequin_{i}.stx')
    shoes = Image.open(stg / 'art/Characters/Farmer/shoeColors.png').convert('RGBA')
    b.u16(shoes.height)
    for y in range(shoes.height):
        for x in range(4):
            rgba(shoes.getpixel((x, y)))
    (out / 'trinkets.bin').write_bytes(b.bytes())
    written.append(out / 'trinkets.bin')
    for n in ('companions', 'Mannequins'):
        written += pack_texture(stg / f'art/TileSheets/{n}.png', out, None)
    return written


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    for p in pack(sys.argv[1] if len(sys.argv) > 1 else root / 'tools/staging', sys.argv[2] if len(sys.argv) > 2 else root / 'assets'):
        print(p.name, p.stat().st_size)
