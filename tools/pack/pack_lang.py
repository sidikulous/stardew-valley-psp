#!/usr/bin/env python3
"""The other languages: staging/lang/<ll>/ (unpack_lang.py) -> assets/lang/<ll>/.

  python3 tools/pack/pack_lang.py STAGING ASSETS SEEN          first: pack_all.py for the English files, with notes in SEEN for the other languages
  python3 tools/pack/pack_lang.py STAGING ASSETS SEEN <ll>     then each language, in any order or at once. "buttons": the buttons of the language menu

As LocalizedContentManager.Load does, a language's file stands in for the English one of the same name: pack_all.py packs the
English staging, then those parts of it again that read a file of the language, and what comes out different is kept.
src/game/core/lang.c opens assets/lang/<ll>/<file> instead of assets/<file> when it is in the index. Little-endian:
  index.bin       "LNG1" | u32 n | n x u32 FNV-1a of the file name, ascending
  <page>.stp      the cells of the English <page>.stx that look different (texts painted on signs), put over it by texture.c:
                  "STP1" | u16 w | u16 h (the page's) | u8 bytes per pixel (1 = STX8, 4 = STX1) | u8 0 | u16 nrect | u16 npal | u16 pal_at
                  npal x RGBA palette entries from pal_at on | nrect x { u16 x, y, w, h } | the rects' pixels, one after the other
                  over a page with several palettes (STXC): "STP2" | u16 w | u16 h | u16 palettes added | u16 how many the page has | u16 ncell | u16 0
                  the palettes, 1 KB each | ncell x { u16 cell, u8 its palette (255 = empty), u8 0 } | ncell x 256 indices
  <file>          any other file whole
  smallfont2.*    the same for the second font of Russian and Chinese (options.c)
  smallfont.sfn   "SFN3" | u16 line | i8 spacing | u8 px_line | u16 n | u16 the default character's record
                  n x { u16 character; the 11 bytes of an SFN2 record (pack_font.py) }, ascending
Texts: a key the language lacks keeps the English text (LoadStringReturnNullIfNotFound). Fonts: only the characters the
language's texts use, and Latin-1. assets/ itself is not touched."""
import hashlib, json, os, shutil, struct, sys, tempfile, zlib
from pathlib import Path
from PIL import Image, ImageChops
import pack_texture
from pack_font import iround, FIRST, LAST, TARGET_LINE, GAP
from pack_strings import fnv
from pack_texture import CELL as PT_CELL, PAGE, cells_of, encode, share_out

CELL = 8
BLANK = 0x2009, 0x200B, 0x3000
LANGS = 'de es fr hu it pt tr ru ja ko zh'.split()   # menu_language.c's codes


def chars(v, acc):
    if isinstance(v, str): acc.update(v)
    else:
        for x in v.values() if isinstance(v, dict) else v if isinstance(v, list) else (): chars(x, acc)


def share(a, b):
    """the same file at a second place, where the disk can do that"""
    try: os.link(a, b)
    except OSError: shutil.copyfile(a, b)


def merged_staging(stg, lang, tmp):
    """the English files, the language's in place of its own; returns the characters of the language's texts, and the files that it changed"""
    for d in ('textures', 'maptex', 'art', 'maps', 'data'): shutil.copytree(stg / d, tmp / d, copy_function=share)
    changed, used = set(), set()

    def put(at, data):
        at.unlink()                            # not into the English file, which it shares
        at.write_bytes(data)
        changed.add(at.relative_to(tmp).as_posix())
    for f in sorted((lang / 'data').rglob('*.json')):
        rel = f.relative_to(lang / 'data')
        at = tmp / 'data' / rel
        if not at.exists(): continue
        en, own = json.loads(at.read_text(encoding='utf-8')), json.loads(f.read_text(encoding='utf-8'))
        if isinstance(en, dict):
            if lang.name in ('ru', 'ja', 'ko', 'zh'): own.pop('JunimoNoteMenu.cs.10786', None)   # the Junimo script has Latin letters only (LoadBaseString)
            en.update(own)       # keeps the English order
            own = en
        chars(own, used)
        text = json.dumps(own, ensure_ascii=False).encode()
        put(at, text)
        if rel.as_posix() == 'Strings/Objects.json': put(tmp / 'data/strings_objects.json', text)
    for f in sorted((lang / 'tex').rglob('*.png')):
        for at in (tmp / 'textures' / f.name, tmp / 'maptex' / f.name, tmp / 'art' / f.relative_to(lang / 'tex')):
            if not at.exists(): continue
            if Image.open(at).size != Image.open(f).size: raise ValueError(f'{f}: another size than the English sheet')
            put(at, f.read_bytes())
    return used, changed


def pack_font(lang, stg, used, out, name='smallfont'):
    src = lang if (lang / f'{name}.font.json').exists() else stg / 'textures'   # Italian has no font of its own
    m, im = json.loads((src / f'{name}.font.json').read_text(encoding='utf-8')), Image.open(src / f'{name}.png').convert('RGBA')
    im = im.getchannel('A')
    glyphs = {g['ch']: (g, im, 1) for g in m['glyphs']}
    if (lang / 'smallfont.more.json').exists():
        more, im2 = json.loads((lang / 'smallfont.more.json').read_text(encoding='utf-8')), Image.open(lang / 'smallfont.more.png').convert('RGBA').getchannel('A')
        han, mid = [g for g in m['glyphs'] if 0x4E00 <= g['ch'] < 0xA000], lambda v: sorted(v)[len(v) // 2]
        for g in more['glyphs']:
            if g['ch'] in glyphs: continue
            k = m['line'] / (g.get('line') or more['line'])
            if han and g['ch'] > 0x2FFF and 'em' in g:   # as large and as high as the font's own
                k = mid([h['a'] + h['b'] + h['c'] for h in han]) / g['em']
                g['oy'] = (mid([h['oy'] for h in han]) + (g['oy'] - g['top']) * k) / k
            glyphs[g['ch']] = g, im2, k
    for c in BLANK: glyphs.setdefault(c, glyphs[32])   # SpriteText finds no picture for these: a gap
    want = sorted(c for c in {ord(c) for c in used} | set(range(FIRST, LAST + 1)) | {m['def']} if c in glyphs)
    lo, line = 0, m['line']
    if line == 15: line = TARGET_LINE   # Fonts/Russian: already the size it has here
    elif line != 33:   # not the Latin face: the rows its characters really use fill the line
        big = [glyphs[c][0] for c in want if c > 0x2FFF and glyphs[c][1] is im]
        top, bot = sorted(g['oy'] for g in big), sorted(g['oy'] + g['sh'] for g in big)
        lo = top[len(top) // 200]
        line = bot[-1 - len(bot) // 200] - lo
    s = TARGET_LINE / line
    tiles = {}
    for c in want:
        g, i, k = glyphs[c]
        w, h = iround(g['sw'] * k * s), iround(g['sh'] * k * s)
        if c in (32, 0xA0, *BLANK) or w <= 0 or h <= 0: continue
        tiles[c] = i.crop((g['sx'], g['sy'], g['sx'] + g['sw'], g['sy'] + g['sh'])).resize((w, h), Image.BOX)
    width = PAGE if len(tiles) > 500 else 256
    place, x, y, row = {}, 0, 0, 0
    for c, t in sorted(tiles.items(), key=lambda t: (-t[1].height, t[0])):
        if x + t.width > width: x, y, row = 0, y + row + GAP, 0
        if y // PAGE != (y + t.height - 1) // PAGE: x, y, row = 0, (y // PAGE + 1) * PAGE, 0   # none across two pages
        place[c] = (x, y)
        x, row = x + t.width + GAP, max(row, t.height)
    alpha = Image.new('L', (width, y + row))
    for c, at in place.items(): alpha.paste(tiles[c], at)
    atlas = Image.new('RGBA', alpha.size, (255, 255, 255, 0))
    atlas.putalpha(alpha)
    recs = []
    for c in want:
        g, _, k = glyphs[c]
        w, h = tiles[c].size if c in tiles else (0, 0)
        v = [round(g[n] * k) - (lo if n == 'oy' else 0) for n in ('ox', 'oy', 'a', 'b', 'c')]
        if c not in tiles: v[:2] = 0, 0       # nothing to draw (Korean's tab lies 184 aside)
        recs.append(struct.pack('<HHHBBbbbBb', c, *place.get(c, (0, 0)), w, h, *v))
    (out / f'{name}.sfn').write_bytes(b'SFN3' + struct.pack('<HbBHH', line, m['spacing'], TARGET_LINE, len(want), want.index(m['def'])) + b''.join(recs))
    pages = -(-atlas.height // PAGE)
    if pages == 1: (out / f'{name}.stx').write_bytes(encode(atlas)[0])
    else:
        for r in range(pages):
            (out / f'{name}.p{r}_0.stx').write_bytes(encode(atlas.crop((0, r * PAGE, width, min(atlas.height, (r + 1) * PAGE))))[0])
        (out / f'{name}.stxi').write_bytes(b'STXI' + struct.pack('<5H', width, atlas.height, PAGE, pages, 1))
    lost = sorted(c for c in {ord(c) for c in used} if c > 32 and c not in glyphs)
    print(f'{lang.name}: {name} {len(want)} characters, {width}x{atlas.height}, rows {lo}..{lo + line} of {m["line"]}; in no font: {"".join(map(chr, lost)) or "none"}')
    return [f'{name}.sfn'] + ([f'{name}.stx'] if pages == 1 else [f'{name}.stxi'] + [f'{name}.p{r}_0.stx' for r in range(pages)])


def fonts(lang, stg, used, dest):
    return pack_font(lang, stg, used, dest) + (pack_font(lang, stg, used, dest, 'smallfont2') if (lang / 'smallfont2.font.json').exists() else [])


def write_index(dest, names):
    hashes = sorted({fnv(n) for n in names})
    assert len(hashes) == len(names), 'hash clash'
    (dest / 'index.bin').write_bytes(b'LNG1' + struct.pack(f'<I{len(hashes)}I', len(hashes), *hashes))


def run_pass(stg, out, seen, known=None, changed=()):
    """pack_all.py on stg. seen/ keeps the picture behind each encoded one, by the hash of the bytes, and each result, by the hash of the picture,
    and in parts.json what each part read and wrote. known: the seen/ of the English pass, whose results are taken over; then only the parts run
    that read one of the changed files, or share a file in out with such a part"""
    real = pack_texture.encode
    seen.mkdir(parents=True, exist_ok=True)

    def encode_and_note(im, tiles=False):
        raw = im.convert('RGBA').tobytes()
        name = 'in-' + hashlib.sha1(struct.pack('<HH?', *im.size, tiles) + raw).hexdigest()
        if known and (known / name).exists():
            note, b = (known / name).read_bytes().split(b'\n', 1)
            return b, note.decode()
        b, note = real(im, tiles)
        (seen / hashlib.sha1(b).hexdigest()).write_bytes(struct.pack('<HH', *im.size) + zlib.compress(raw, 1))
        if not known: (seen / name).write_bytes(note.encode() + b'\n' + b)
        return b, note
    pack_texture.encode = encode_and_note              # before pack_all.py and its converters are imported
    import pack_all
    todo, files = pack_all.parts(stg, out), {}
    if known:
        files = json.loads((known / 'parts.json').read_text(encoding='utf-8'))
        run, more = set(), {n for n, (read, _) in files.items() if not changed.isdisjoint(read)}
        while more:
            run |= more
            shared = {f for n in more for f in files[n][1]}
            more = {n for n, (_, own) in files.items() if n not in run and not shared.isdisjoint(own)}
        for n, part in todo:
            if n in run: part()
        return
    here, now = [str(stg) + os.sep, str(out) + os.sep], [set(), set()]

    def opened(event, args):
        if event in ('open', 'sdwv.picture') and isinstance(args[0], (str, os.PathLike)):
            for root, into in zip(here, now):
                if (p := os.path.normpath(args[0])).startswith(root): into.add(p[len(root):].replace(os.sep, '/'))
    sys.addaudithook(opened)
    for n, part in todo:
        assert n not in files, n
        for s in now: s.clear()
        part()
        assert now[0], f"{n}: read nothing"
        files[n] = [sorted(s) for s in now]
    (seen / 'parts.json').write_text(json.dumps(files), encoding='utf-8')


def picture(b, *seen):
    name = hashlib.sha1(b).hexdigest()
    f = next((s / name for s in seen if (s / name).exists()), None)
    if not f: return None
    p = f.read_bytes()
    im = Image.frombytes('RGBA', struct.unpack_from('<HH', p), zlib.decompress(p[4:]))
    return Image.composite(im, Image.new('RGBA', im.size), im.getchannel('A').point(lambda a: 255 if a else 0))   # unseen colours don't count


def patch_cells(en, a, b):
    n, = struct.unpack_from('<H', en, 8)
    pals = [list(struct.unpack_from('=256I', en, 10 + 1024 * k)) for k in range(n)]
    now = cells_of(b, a)
    diff = [i for i, c in enumerate(now) if c]
    if not diff: return b''
    sets = [set(c for r in now[i][2] for c in r) - {0} for i in diff]
    known = [set(p) for p in pals]
    clear = [any(c == 0 for r in now[i][2] for c in r) for i in diff]
    pal_of = [255 if not s else next((k for k, p in enumerate(known) if s <= p and (not z or pals[k][0] == 0)), None) for s, z in zip(sets, clear)]
    new, more = [], [i for i, p in enumerate(pal_of) if p is None]
    for i, k in zip(more, share_out([sets[i] for i in more], new)): pal_of[i] = n + k
    if n + len(new) > 254: return None
    pals += [[0] * (len(p) < 256) + sorted(p) + [0] * (255 - len(p)) for p in new]
    head, pix = b'', bytearray()
    for i, k in zip(diff, pal_of):
        head += struct.pack('<HBB', i, k, 0)
        lut = {} if k == 255 else {c: j for j, c in reversed(list(enumerate(pals[k])))}
        cell = bytearray(256)
        for v, r in enumerate(now[i][2]):
            for u, c in enumerate(r): cell[v * 16 + u] = lut[c] if c else 0
        pix += cell
    return b'STP2' + struct.pack('<6H', *a.size, len(new), n, len(diff), 0) + b''.join(struct.pack('=256I', *p) for p in pals[n:]) + head + bytes(pix)


def patch(en, own, a, b):
    """STP1 or STP2 bytes that turn the English page en (picture a) into the language's (picture b); None = store the page whole, b'' = nothing to see"""
    if not a or not b or a.size != b.size: return None
    w, h = a.size
    if en[:4] == b'STXC': return patch_cells(en, a, b)
    d = ImageChops.difference(a, b).split()
    d = ImageChops.lighter(ImageChops.lighter(d[0], d[1]), ImageChops.lighter(d[2], d[3]))
    rects = []
    for y in range(0, h, CELL):
        x0 = None
        for x in range(0, w + CELL, CELL):
            hit = x < w and d.crop((x, y, min(w, x + CELL), min(h, y + CELL))).getbbox()
            if hit and x0 is None: x0 = x
            if not hit and x0 is not None:
                rects.append((x0, y, min(x, w) - x0, min(CELL, h - y)))
                x0 = None
    if not rects: return b''
    bpp, pal, more, pix = 1 if en[:4] == b'STX8' else 4, [], [], bytearray()
    if bpp == 1:
        n, = struct.unpack_from('<H', en, 8)
        pal, idx = [tuple(en[10 + 4 * i:14 + 4 * i]) for i in range(n)], en[10 + 4 * n:]
        near, full = {}, []

        def index(c):
            if c in near: return near[c]
            if c in pal: i = pal.index(c)
            elif len(pal) + len(more) < 256: more.append(c); i = len(pal) + len(more) - 1
            else: full.append(c); i = 0
            near[c] = i
            return i
    pa, pb = a.load(), b.load()
    for x, y, rw, rh in rects:
        for v in range(y, y + rh):
            for u in range(x, x + rw):
                if bpp == 4: pix += bytes(pb[u, v])
                else: pix.append(idx[v * w + u] if pa[u, v] == pb[u, v] else index(pb[u, v]))
    if bpp == 1 and full: return None              # more than 256 colours together
    return b'STP1' + struct.pack('<HHBBHHH', w, h, bpp, 0, len(rects), len(more), len(pal)) + b''.join(map(bytes, more)) \
        + b''.join(struct.pack('<4H', *r) for r in rects) + bytes(pix)


def pack(stg, assets, en_seen, ll):
    lang, dest = stg / 'lang' / ll, assets / 'lang' / ll
    with tempfile.TemporaryDirectory(prefix=f'{ll}-', dir=en_seen.parent, ignore_cleanup_errors=True) as t:
        tmp, out, seen = Path(t) / 'stg', Path(t) / 'out', Path(t) / 'seen'
        used, changed = merged_staging(stg, lang, tmp)
        out.mkdir()
        run_pass(tmp, out, seen, en_seen, changed)
        shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True)
        names, whole = [], []
        for f in sorted(out.iterdir()):
            if f.name.startswith('smallfont.') or f.name.endswith('.json'): continue
            en, own = (assets / f.name).read_bytes(), f.read_bytes()
            if en == own: continue
            if f.suffix == '.stx':
                p = patch(en, own, picture(en, en_seen), picture(own, seen, en_seen))
                if p == b'': continue
                if p and len(p) < len(own):
                    f = f.with_suffix('.stp')
                    own = p
            if f.suffix not in ('.bin', '.stp'): whole.append(f.name)
            (dest / f.name).write_bytes(own)
            names.append(f.name)
    names += fonts(lang, stg, used, dest)
    write_index(dest, names)
    size = lambda p: sum((dest / n).stat().st_size for n in names if p(n))
    print(f'{ll}: {len(names)} files, {size(lambda n: True)} bytes: texts and tables {size(lambda n: n.endswith(".bin"))}, font {size(lambda n: n.startswith("smallfont"))}, '
          f'pictures {size(lambda n: n.endswith(".stp"))}, whole files {whole}', flush=True)


def buttons(stg, assets):
    """assets/lang/buttons.stx: LanguageSelectionMenu's buttons at a quarter of their 372x83 (by sprite index, then hovered)"""
    im = Image.open(stg / 'lang/buttons/LanguageButtons.png').convert('RGBA')
    out = Image.new('RGBA', (186, 7 * 42))
    for i in range(14):
        for hover in (0, 1):
            x, y = 174 * (i // 7), i % 7 * 78 + 39 * hover
            if y < im.height: out.paste(im.crop((x, y, x + 174, y + 40)).resize((93, 21), Image.BOX), (i // 7 * 93, i % 7 * 42 + 21 * hover))
    (assets / 'lang').mkdir(parents=True, exist_ok=True)
    (assets / 'lang/buttons.stx').write_bytes(encode(out)[0])


if __name__ == '__main__':
    if len(sys.argv) not in (4, 5): sys.exit(__doc__)
    stg, assets, seen = (Path(a).resolve() for a in sys.argv[1:4])            # one name for each file: Windows has short ones too
    if len(sys.argv) == 4:
        shutil.rmtree(seen, ignore_errors=True)
        assets.mkdir(parents=True, exist_ok=True)
        run_pass(stg, assets, seen)
    elif sys.argv[4] == 'buttons': buttons(stg, assets)
    else: pack(stg, assets, seen, sys.argv[4])
