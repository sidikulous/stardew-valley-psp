"""pack_font: staging/textures/smallfont.{png,font.json} -> assets/smallfont.stx (pre-shrunk atlas) + .sfn.

The real SmallFont is ~33 font units per line; the engine draws it at FONT_TARGET_LINE (16) px/line.
Instead of stretching full-size glyphs at runtime (nearest sampling at 16/33 drops/doubles columns),
each glyph is box-filtered OFFLINE to the exact px size the runtime used to draw it
(iround(sw*s) x iround(sh*s), s = TARGET_LINE/line) and shelf-packed into a small atlas sampled 1:1.
Pen metrics (a/b/c/spacing/ox/oy/line) stay in font units, so eng_text_width and every glyph's
on-screen position/size are unchanged; only the sampled pixels differ.

SFN2 layout (little-endian), consumed by src/engine/font.c:
  'S','F','N','2'
  u16 line          vertical line spacing (font units)
  i8  spacing       extra advance added between glyphs (font units)
  u8  first         first char code covered (32)
  u8  count         number of records (224 => 32..255 inclusive)
  u8  px_line       on-screen line the atlas was shrunk for (must == FONT_TARGET_LINE)
  count x record (11 bytes each, for char first..first+count-1):
    u16 sx, u16 sy   glyph rect origin in the PRE-SHRUNK atlas (px)
    u8  sw, u8  sh   glyph size in the pre-shrunk atlas (px) == on-screen size, drawn 1:1
    i8  ox, i8  oy   draw offset from the pen (font units)
    i8  a            left side bearing  (font units)
    u8  b            glyph advance width (font units)
    i8  c            right side bearing (font units)
  With letters beyond Latin-1 (MORE; smallfont, where the languages are unpacked) the file is an SFN3, see pack_lang.py.
  advance for a glyph = a + b + c (+ spacing between glyphs). Missing chars use the default glyph.
"""
import json
import math
import struct
from pathlib import Path
from PIL import Image
from pack_texture import encode

FIRST, LAST = 32, 255   # Latin-1
MORE = 'őışŐŰűĞğİŞ'     # SpriteText's Latin sheet has them (the names in the credits): from another language's SmallFont, the same face
TARGET_LINE = 16        # == FONT_TARGET_LINE in src/engine/font.h (font_load rejects a mismatch)
ATLAS_W = 128           # shelf width; ~95 glyphs at ~10x13 px fit in 128 x <64
GAP = 1                 # ponytail: 1px gutter; 1:1 nearest never bleeds, kept as cheap insurance


def iround(f):          # == eng_internal.h iround (floor(f+0.5)); 16*sw/33 is never a .5 tie
    return math.floor(f + 0.5)


def pack_font(stg: Path, out: Path, name='smallfont', target=TARGET_LINE):   # target None: a quarter, the size everything else of the original has here
    j, png = stg / f'textures/{name}.font.json', stg / f'textures/{name}.png'
    m = json.loads(j.read_text(encoding='utf-8'))
    by_ch = {g['ch']: g for g in m['glyphs']}
    dflt = by_ch.get(m['def']) or m['glyphs'][0]
    quarter, s = not target, target / m['line'] if target else 0.25
    target = target or iround(m['line'] * s)
    src = Image.open(png).convert('RGBA')
    # ponytail: SmallFont is pure white + alpha; shrink alpha only (no premultiply dance). Assert it.
    assert all(c[:3] == (255, 255, 255) for _, c in src.getcolors(1 << 24) if c[3]), 'smallfont not white+alpha'
    alpha = src.getchannel('A')

    glyphs = [by_ch.get(ch, dflt) for ch in range(FIRST, LAST + 1)]
    far, more = stg / f'lang/hu/{name}.font.json', []
    if not quarter and (stg / 'lang').exists():      # not in the synthetic staging of test/run.sh
        n = json.loads(far.read_text(encoding='utf-8'))
        assert (n['line'], n['spacing']) == (m['line'], m['spacing']), 'not the same face'
        a2, w0 = Image.open(far.with_name(f'{name}.png')).convert('RGBA').getchannel('A'), alpha.width
        both = Image.new('L', (w0 + a2.width, max(alpha.height, a2.height)))
        both.paste(alpha, (0, 0)); both.paste(a2, (w0, 0))
        alpha = both
        more = sorted(({**g, 'sx': g['sx'] + w0} for g in n['glyphs'] if chr(g['ch']) in MORE and g['ch'] not in by_ch), key=lambda g: g['ch'])
        glyphs += more
    # shrink each distinct source rect to its on-screen size; spaces/empties get a 0x0 rect
    tiles = {}
    for g in glyphs:
        key = (g['sx'], g['sy'], g['sw'], g['sh'])
        if key in tiles:
            continue
        w, h = iround(g['sw'] * s), iround(g['sh'] * s)
        if g['ch'] == 32 or w <= 0 or h <= 0:
            tiles[key] = None   # drawn as nothing (eng_draw_text skips ' '; push culls w/h <= 0)
            continue
        a = alpha.crop((g['sx'], g['sy'], g['sx'] + g['sw'], g['sy'] + g['sh']))
        if quarter:   # on the 4 px grid of its line, so that all letters stand on one baseline
            top, low = g['oy'] // 4, -(-(g['oy'] + g['sh']) // 4)
            im = Image.new('L', (4 * w, 4 * (low - top)))
            im.paste(a.resize((4 * w, g['sh']), Image.BOX), (0, g['oy'] - 4 * top))
            a, w, h, g['oy'] = im, w, low - top, 4 * top
        a = a.resize((w, h), Image.BOX)
        tiles[key] = a

    # shelf pack, tallest first
    place, x, y, row_h = {}, 0, 0, 0
    for key, a in sorted(((k, a) for k, a in tiles.items() if a), key=lambda t: -t[1].height):
        if x + a.width > ATLAS_W:
            x, y, row_h = 0, y + row_h + GAP, 0
        place[key] = (x, y)
        x, row_h = x + a.width + GAP, max(row_h, a.height)
    atlas_a = Image.new('L', (ATLAS_W, y + row_h))
    for key, (px, py) in place.items():
        atlas_a.paste(tiles[key], (px, py))
    atlas = Image.new('RGBA', atlas_a.size, (255, 255, 255, 0))
    atlas.putalpha(atlas_a)

    def rec(g):
        key = (g['sx'], g['sy'], g['sw'], g['sh'])
        a = tiles[key]
        (px, py), w, h = place.get(key, (0, 0)), (a.width if a else 0), (a.height if a else 0)
        return struct.pack('<HHBBbbbBb', px, py, w, h, g['ox'], g['oy'], g['a'], g['b'] & 0xff, g['c'])

    count = LAST - FIRST + 1
    if more:   # SFN3, as pack_lang.py writes it: each record behind its character
        chars = [*range(FIRST, LAST + 1), *(g['ch'] for g in more)]
        buf = b'SFN3' + struct.pack('<HbBHH', m['line'], m['spacing'], target, len(chars), chars.index(m['def']))
        buf += b''.join(struct.pack('<H', c) + rec(g) for c, g in zip(chars, glyphs))
    else:
        buf = b'SFN2' + struct.pack('<HbBBB', m['line'], m['spacing'], FIRST, count, target)
        buf += b''.join(rec(g) for g in glyphs)
    sfn, stx = out / f'{name}.sfn', out / f'{name}.stx'
    sfn.write_bytes(buf)
    b, note = encode(atlas)
    stx.write_bytes(b)
    print(f'{name}: {src.width}x{src.height} -> {atlas.width}x{atlas.height} atlas (x{s:.4f}, {note}); '
          f'{len(glyphs)} glyphs, line {m["line"]} -> {buf[:4].decode()} {len(buf)} bytes')
    return [sfn, stx]
