#!/usr/bin/env python3
"""PNG -> .stx  (byte layout = src/engine/texture.c), little-endian:
    STX1: 0 "STX1" | 4 u16 w | 6 u16 h | 8 u8[w*h*4] row-major R,G,B,A               (GU_PSM_8888, 4 B/px)
    STX8: 0 "STX8" | 4 u16 w | 6 u16 h | 8 u16 n (1..256) | 10 u8[n*4] palette R,G,B,A
          | 10+4n u8[w*h] row-major palette indices                                   (GU_PSM_T8 + 8888 CLUT, 1 B/px)
          Palette entry 0 is (0,0,0,0) whenever the image has a transparent pixel or n < 256, so the
          engine's zeroed width padding / guard row (index 0) samples transparent, like STX1's zero bytes.

    STXC: 0 "STXC" | 4 u16 w | 6 u16 h | 8 u16 n (1..254) | 10 n x u8[256*4] palettes R,G,B,A, entry 0 of each (0,0,0,0) if there is room
          | u8[ceil(h/16) * ceil(w/16)] the palette of each cell of 16 px, row-major, 255 = nothing to see in it
          | u8[w*h] row-major indices into the cell's palette                         (GU_PSM_T8, 1 B/px and 1 KB a palette)

Nothing is reduced: every visible pixel keeps its colour. alpha==0 pixels are normalized to (0,0,0,0) (render-equivalent: the
engine's alpha test drops a==0 texels whatever their RGB). Then (encode)
    <= 256 colors                     -> STX8
    else                              -> STXC, cells that show parts of one picture under one palette as far as 255 colours go
    where STXC would be bigger        -> STX1 (byte-exact, no normalization)

512px split: the GE can't sample past 512 per axis (texture.c clamps, keeping top-left).
A sheet wider/taller than 512 is cut on a 512 grid into pages
    <name>.p<row>_<col>.stx        (page (r,c) covers x in [c*512, c*512+pw), y in [r*512, ...))
plus an index <name>.stxi (14 bytes LE):
    0 char[4] "STXI" | 4 u16 full_w | 6 u16 full_h | 8 u16 page (512) | 10 u16 rows | 12 u16 cols
Each page picks its format (and gets its own palettes) independently.
Edge pages are the remainder size (not padded). No unsplit <name>.stx is written in that case.
Sprite at (x,y) lives in page (y//512, x//512) at (x%512, y%512); Stardew grids (16/32px) divide 512,
so grid-aligned cells never straddle a page.

usage: pack_texture.py in.png out_dir [--meta in.meta.json]
"""
import json, struct, sys
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageChops, ImageStat
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'unpack'))
import fast

PAGE = 512  # TEX_MAX_DIM in src/engine/eng_internal.h
CELL = 16   # texture.c TEX_CELL


@lru_cache(maxsize=96)
def _picture(path, stamp):
    return Image.open(path).convert('RGBA')


def picture(path):
    """a picture file as RGBA. The same one is given to all who ask: not to be drawn on"""
    s = Path(path).stat()
    sys.audit('sdwv.picture', str(path))       # pack_lang.py notes who reads what
    return _picture(str(path), (s.st_mtime_ns, s.st_size))


def _visible(im):
    return im.getchannel('A').point(lambda a: 255 if a else 0)


def decode(b):
    """STX1/STX8/STXC bytes -> RGBA Image (what the GE samples)."""
    w, h = struct.unpack_from('<HH', b, 4)
    if b[:4] == b'STX1':
        return Image.frombytes('RGBA', (w, h), b[8:8 + w * h * 4])
    n, = struct.unpack_from('<H', b, 8)
    if b[:4] == b'STXC':
        cw, ch = -(-w // CELL), -(-h // CELL)
        at = 10 + 1024 * n
        cells, idx = b[at:at + cw * ch], Image.frombytes('L', (w, h), b[at + cw * ch:at + cw * ch + w * h])
        out = Image.new('RGBA', (w, h))
        for i, k in enumerate(cells):
            x, y = i % cw * CELL, i // cw * CELL
            box = (x, y, min(w, x + CELL), min(h, y + CELL))
            if k == 255: continue
            p = Image.frombytes('P', (box[2] - x, box[3] - y), idx.crop(box).tobytes())
            p.putpalette(b[10 + 1024 * k:10 + 1024 * (k + 1)], rawmode='RGBA')
            out.paste(p.convert('RGBA'), (x, y))
        return out
    assert b[:4] == b'STX8', b[:4]
    p = Image.frombytes('P', (w, h), b[10 + 4 * n:10 + 4 * n + w * h])
    p.putpalette(b[10:10 + 4 * n] + bytes(4 * (256 - n)), rawmode='RGBA')
    return p.convert('RGBA')


def err_stats(ref, got):
    """(mean, max) abs channel err over ref's visible px; a==0 px compare as (0,0,0,0)."""
    vis, z = _visible(ref), Image.new('RGBA', ref.size)
    d = ImageChops.difference(Image.composite(ref, z, vis), Image.composite(got, z, vis))
    if not vis.getbbox():
        return 0.0, 0
    s = ImageStat.Stat(d, vis)
    return sum(s.mean) / 4, max(hi for _, hi in s.extrema)


def _stx8(size, pal, idx):
    return b'STX8' + struct.pack('<HHH', *size, len(pal)) + b''.join(bytes(c) for c in pal) + idx


def cells_of(im, old):
    """[(x, y, pixels as u32 rows)] of the 16 px cells of a normalized picture, row-major; None where it is the same as the old one"""
    w, h = im.size
    now, was = im.tobytes(), old.tobytes()
    px, out = memoryview(now).cast('I'), []
    for y in range(0, h, CELL):
        for x in range(0, w, CELL):
            rows = [(v * w + x, v * w + min(w, x + CELL)) for v in range(y, min(h, y + CELL))]
            out.append((x, y, [px[p:q].tolist() for p, q in rows]) if any(now[4 * p:4 * q] != was[4 * p:4 * q] for p, q in rows) else None)
    return out


def share_out(sets, pals, most=255):
    """puts each colour set into the palette (a set, pals grows) that needs the fewest new colours; -> palette of each"""
    out = [0] * len(sets)
    for i in sorted(range(len(sets)), key=lambda i: (-len(sets[i]), i)):
        s, best = sets[i], None
        for k, p in enumerate(pals):
            new = len(s - p)
            if len(p) + new <= most and (best is None or new < best[0]): best = new, k
            if best and not best[0]: break
        if best is None: pals.append(set(s)); best = 0, len(pals) - 1
        else: pals[best[1]] |= s
        out[i] = best[1]
    return out


def normalized(im):
    im = im.convert('RGBA')
    return Image.composite(im, Image.new('RGBA', im.size), _visible(im))


def encode(im, tiles=False):
    """-> (bytes, note). See module docstring for the choice. tiles: the cells are drawn one by one (map atlases)"""
    im = im.convert('RGBA')
    n_im = normalized(im)
    cols = n_im.getcolors(256)
    if cols:
        pal = sorted(c for _, c in cols)                       # (0,0,0,0) is the minimum -> slot 0 if present
        if pal[0] != (0, 0, 0, 0) and len(pal) < 256:
            pal.insert(0, (0, 0, 0, 0))
        return _stx8(im.size, pal, fast.stx8_index(n_im.tobytes(), b''.join(map(bytes, pal)))), f'STX8 {len(pal)} colors'
    n, b = fast.stxc(n_im.tobytes(), *im.size, tiles)
    if n and 10 + len(b) < 8 + im.width * im.height * 4:
        return b'STXC' + struct.pack('<HHH', *im.size, n) + b, f'STXC {n} palettes'
    return b'STX1' + struct.pack('<HH', *im.size) + im.tobytes(), 'STX1'


def stx_bytes(im, tiles=False):
    return encode(im, tiles)[0]


def _write(p, im, notes):
    b, note = encode(im)
    p.write_bytes(b)
    notes.append(f'{p.name}: {note}')


def pack_texture(png, out_dir, meta=None, notes=None):
    """Returns list of files written. notes (list) collects per-file format lines."""
    notes = [] if notes is None else notes
    im = picture(png)
    w, h = im.size
    if meta:
        m = json.loads(Path(meta).read_text(encoding='utf-8'))
        if (m.get('w', w), m.get('h', h)) != (w, h):
            raise ValueError(f'{png}: meta says {m.get("w")}x{m.get("h")}, image is {w}x{h}')
    if not (0 < w <= 0xFFFF and 0 < h <= 0xFFFF):
        raise ValueError(f'{png}: bad size {w}x{h}')
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    name = Path(png).name.removesuffix('.png')
    if w <= PAGE and h <= PAGE:
        p = out_dir / f'{name}.stx'
        _write(p, im, notes)
        (out_dir / f'{name}.stxi').unlink(missing_ok=True)   # what an earlier size left behind
        return [p]
    (out_dir / f'{name}.stx').unlink(missing_ok=True)   # the engine would take it before the pages
    rows, cols = -(-h // PAGE), -(-w // PAGE)
    out = []
    for r in range(rows):
        for c in range(cols):
            box = (c * PAGE, r * PAGE, min(w, (c + 1) * PAGE), min(h, (r + 1) * PAGE))
            p = out_dir / f'{name}.p{r}_{c}.stx'
            _write(p, im.crop(box), notes)
            out.append(p)
    idx = out_dir / f'{name}.stxi'
    idx.write_bytes(b'STXI' + struct.pack('<5H', w, h, PAGE, rows, cols))
    return out + [idx]


if __name__ == '__main__':
    a = sys.argv[1:]
    notes = []
    if len(a) in (2, 4):
        for p in pack_texture(a[0], a[1], a[3] if len(a) == 4 else None, notes):
            print(p)
    else:
        sys.exit(__doc__)
    print('\n'.join(notes))
