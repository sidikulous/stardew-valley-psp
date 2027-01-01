#!/usr/bin/env python3
"""The other languages of your copy of the game -> staging/lang/<ll>/.

  python3 tools/unpack/unpack_lang.py CONTENT STAGING [de es fr hu it pt tr ru ja ko zh buttons]     default: everything in this copy

  data/<Content path>.json     Data, Strings, Characters/Dialogue: as in staging/data
  tex/<Content path>.png       every translated sheet. pack_lang.py puts it in place of the English one
  smallfont.*                  Fonts/SmallFont; smallfont.more.*: characters of the texts that it lacks; smallfont2.* (ru, zh): the font of their own option
  ../buttons/*.png             the buttons of the language menu and of the title screen
"<name>_international" is the file of each language that has no file of its own (LocalizedContentManager.Load)."""
import re, shutil, sys
from pathlib import Path
from PIL import Image
from unpack import write_font
from xnb import Font, Texture, load, write_json

LANGS = {'de': 'de-DE', 'es': 'es-ES', 'fr': 'fr-FR', 'hu': 'hu-HU', 'it': 'it-IT', 'pt': 'pt-BR', 'tr': 'tr-TR', 'ru': 'ru-RU', 'ja': 'ja-JP', 'ko': 'ko-KR', 'zh': 'zh-CN'}
BITMAP = {'ja': 'Japanese', 'ko': 'Korean', 'zh': 'Chinese'}          # SpriteText's font where the language has other than Latin letters
GLYPH = 'sx', 'sy', 'sw', 'sh', 'ox', 'oy', 'a', 'b', 'c'


def save(tex, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tex.image().save(path, compress_level=1)


def sheet(glyphs, path):
    """[(character, (picture, its nine numbers), more)] on one picture -> their entries for a .font.json"""
    cell = max(max(g[2], g[3]) for _, (_, g), _ in glyphs) + 1
    cols = 1024 // cell
    out, rows = Image.new('RGBA', (1024, -(-len(glyphs) // cols) * cell)), []
    for i, (ch, (im, g), more) in enumerate(glyphs):
        x, y = i % cols * cell, i // cols * cell
        out.paste(im.crop((g[0], g[1], g[0] + g[2], g[1] + g[3])), (x, y))
        rows.append({'ch': ch, **dict(zip(GLYPH, (x, y) + tuple(g[2:]))), **more})
    out.save(path, compress_level=1)
    return rows


class Fonts:
    def __init__(self, content):
        self.folder, self.open = content / 'Fonts', {}

    def sprite(self, name):
        """(line, {character: (picture, numbers)}) of a SpriteFont"""
        if name not in self.open:
            f = load(self.folder / f'{name}.xnb')
            im = f.texture.image()
            self.open[name] = f.line, {c: (im, g) for c, g in f.glyphs.items()}
        return self.open[name]

    def bitmap(self, name):
        """the same of an AngelCode font: <name>.fnt and its pages"""
        xml = (self.folder / f'{name}.fnt').read_text(encoding='utf-8-sig')
        tags = lambda tag: [dict(re.findall(r'(\w+)="([^"]*)"', t)) for t in re.findall(f'<{tag} ([^>]*)>', xml)]
        files, pages, out = {p['id']: p['file'] for p in tags('page')}, {}, {}
        for c in tags('char'):
            n = {k: int(v) for k, v in c.items() if re.fullmatch(r'-?\d+', v)}
            if c['page'] not in pages: pages[c['page']] = load((self.folder / name).parent / f'{files[c["page"]]}.xnb').image()
            out[n['id']] = pages[c['page']], (n['x'], n['y'], n['width'], n['height'], n['xoffset'], n['yoffset'], 0, n['xadvance'], 0)
        return int(tags('common')[0]['lineHeight']), out


def size_of(glyphs):
    """how large the Chinese characters of a font are, and where they begin"""
    big = [g for c, (_, g) in glyphs.items() if 0x4E00 <= c < 0xA000]
    middle = lambda v: sorted(v)[len(v) >> 1]
    return {'em': middle([sum(g[6:]) for g in big]), 'top': middle([g[5] for g in big])} if big else {}


def missing(fonts, ll, folder):
    """smallfont.more: the characters of the texts that SmallFont lacks, from SpriteText's font, else from SmallFont of another language.
    The original shows an asterisk or a gap there: names in the credits, 20 kanji of the Japanese texts, two characters of the Chinese."""
    own = f'SmallFont.{LANGS[ll]}'
    have = fonts.sprite(own if (fonts.folder / f'{own}.xnb').is_file() else 'SmallFont')[1]
    used = {ord(c) for f in (folder / 'data').rglob('*.json') for c in set(f.read_text(encoding='utf-8'))}
    lost, rows = sorted(c for c in used if c > 32 and c not in have), []
    others = [f for f in ([f'SmallFont.zh-CN', 'Chinese_round/SmallFont.zh-CN'] if ll in BITMAP else []) + ['SmallFont.tr-TR', 'SmallFont'] if (fonts.folder / f'{f}.xnb').is_file()]
    for get, name in ([(fonts.bitmap, BITMAP[ll])] if ll in BITMAP else []) + [(fonts.sprite, f) for f in others]:
        if not lost: break
        line, glyphs = get(name)
        more = {'line': line, **size_of(glyphs)}
        found = [c for c in lost if c in glyphs and glyphs[c][1][2] > 1]
        rows += [(c, glyphs[c], more) for c in found]
        lost = [c for c in lost if c not in found]
    if rows: write_json(folder / 'smallfont.more.json', {'glyphs': sheet(rows, folder / 'smallfont.more.png')}, None)


def second(fonts, content, ll, folder):
    """Options.useChineseSmoothFont: Fonts/Chinese_round for everything. Options.useAlternateFont: Fonts/Russian"""
    if ll == 'zh': write_font(load(content / 'Fonts/Chinese_round/SmallFont.zh-CN.xnb'), folder, 'smallfont2')
    if ll == 'ru':
        line, glyphs = fonts.bitmap('Russian')
        write_json(folder / 'smallfont2.font.json', {'line': line, 'spacing': 0, 'def': 32, 'glyphs': sheet([(c, g, {}) for c, g in glyphs.items()], folder / 'smallfont2.png')}, None)


def buttons(content, out):
    for rel in 'LooseSprites/LanguageButtons', 'Minigames/TitleButtons': save(load(content / f'{rel}.xnb'), out / f'lang/buttons/{rel.split("/")[1]}.png')


def language(content, out, ll):
    end, folder, fonts, n = f'.{LANGS[ll]}.xnb', out / 'lang' / ll, Fonts(content), [0, 0]
    files = [f.relative_to(content).as_posix() for f in content.rglob('*.xnb')]
    own = {f.removesuffix('_international.xnb'): f for f in files if f.endswith('_international.xnb')}
    own.update({f.removesuffix(end): f for f in files if f.endswith(end)})
    shutil.rmtree(folder, ignore_errors=True)
    for rel, f in own.items():
        if rel.startswith('Fonts/') and rel != 'Fonts/SmallFont': continue       # the port draws every text in SmallFont
        v = load(content / f)
        if isinstance(v, Font): write_font(v, folder, 'smallfont')
        elif isinstance(v, Texture): save(v, folder / f'tex/{rel}.png')
        else: write_json(folder / f'data/{rel}.json', v)
        n[isinstance(v, Texture)] += 1
    missing(fonts, ll, folder)
    second(fonts, content, ll, folder)
    print(f'{ll}: {n[0]} texts, {n[1]} sheets')


def languages(content):
    """those that this copy of the game has"""
    return [ll for ll, cc in LANGS.items() if any((content / 'Strings').glob(f'*.{cc}.xnb'))]


if __name__ == '__main__':
    if len(sys.argv) < 3: sys.exit(__doc__)
    src, dst = map(Path, sys.argv[1:3])
    for code in sys.argv[3:] or languages(src) + ['buttons']: buttons(src, dst) if code == 'buttons' else language(src, dst, code)
