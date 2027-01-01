#!/usr/bin/env python3
"""The movie theater (src/game/events/theater*.c, cranegame.c).   usage: pack_movies.py [staging_dir] [assets_dir]
  movies.bin   the ids.py Bin frame, magic "MOV1":
     u16 n movies { str Id | u8 Seasons as bits (0 = null: every season) | u8 YearModulus | u8 YearRemainder (0 = null) | u8 SheetIndex | str Title | str Description
                    strs Tags | u16 n CranePrizes { spawn | u8 Rarity } | u8 n ClearDefaultCranePrizeGroups { u8 }
                    u16 n Scenes { i8 Image | str Music | str Sound | u16 MessageDelay | str Script | str Text | u8 Shake | str ResponsePoint } }
     u16 n NPCs   { str NPCName | u16 n Reactions { str Tag | str Response | strs Whitelist | 3 x (BeforeMovie, DuringMovie, AfterMovie)
                    { u8 there | [str ResponsePoint | str Script | str Text] } } }
     u16 n Concessions { str Id | str Name | str DisplayName | str Description | u16 Price | u8 SpriteIndex | strs ItemTags }
     u16 n ConcessionTastes { str Name | strs LovedTags | strs LikedTags | strs DislikedTags }
     Texts keep their [LocalizedText] tokens: Strings/Movies, MovieReactions and MovieConcessions are in strings.bin.
     u16 n crane prizes { str qualified id | u16 x | u16 y | u8 w | u8 h }, their pictures in craneprizes.stx
  (the films' pictures, concessions.stx and moviebeam.stx are pack_event_art.py's)
  movieposters.stx   their posters, 13 x 19 each, 16 apart
  cranegame.stx, craneprizes.stx   LooseSprites/CraneGame and the prizes, without what Effects/ShadowRemove leaves out (alpha under 0.8)
  movietheater_joja_t.stx          movietheater_t.stx with MovieTheaterJoja_TileSheet's pictures
"""
import json, os, sys, tempfile
from pathlib import Path
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ids import Bin, Db   # noqa: E402
from pack_map import pack_map   # noqa: E402
from pack_texture import encode, picture   # noqa: E402

SNACKS = 'LooseSprites\\Concessions'


# CraneGame.GameLogic's own prizes; Data/Movies adds its CranePrizes
PRIZES = ['(F)' + i for i in '1760 1761 1762 1763 1764 1365 1669 1960 1961 1294 1918 FancyHousePlant5 FancyHousePlant4 1440 985 984 1917 1307 1471 1375 986 989'.split()] + \
         ['(BC)' + i for i in '2 107 36 48 184 188 192 204 44 40 41 43 42 47'.split()] + ['(O)' + i for i in '107 749 688 288 809'.split()]


def lit(im):   # Effects/ShadowRemove
    im = im.convert('RGBA')
    im.putdata([p if p[3] >= 204 else (0, 0, 0, 0) for p in im.getdata()])
    return im


def prizes(stg):   # their pictures, ParsedItemData.GetSourceRect: [(id, x, y, w, h)], the sheet
    movies = json.loads((stg / 'data/Data/Movies.json').read_text(encoding='utf-8'))
    furn = json.loads((stg / 'data/Data/Furniture.json').read_text(encoding='utf-8'))
    ids = PRIZES + sorted({c['ItemId'] for m in movies for c in m['CranePrizes'] or []} - set(PRIZES))
    pics = []
    for q in ids:
        kind, i = q[1:].split(')')
        if kind == 'F':
            r = furn[i].split('/')
            w, h = map(int, r[2].split())
            tex = r[9].replace('\\', '/') if len(r) > 9 and r[9] else 'TileSheets/furniture'
            n = int(r[8]) if len(r) > 8 and r[8] else int(i)
            path, cell, w, h = f'art/{tex}.png', (16, 16), w * 16, h * 16
        elif kind == 'BC':
            path, n, cell, w, h = 'art/TileSheets/Craftables.png', int(i), (16, 32), 16, 32
        else:
            path, n, cell, w, h = 'textures/springobjects.png', int(i), (16, 16), 16, 16
        im = picture(stg / path)
        x, y = n % (im.width // cell[0]) * cell[0], n // (im.width // cell[0]) * cell[1]
        pics.append((q, im.crop((x, y, x + w, y + h))))
    rows, sheet = [], Image.new('RGBA', (256, 256))
    x = y = high = 0
    for q, im in sorted(pics, key=lambda p: -p[1].height):
        if x + im.width > 256:
            x, y, high = 0, y + high, 0
        sheet.paste(im, (x, y))
        rows.append((q, x, y, im.width, im.height))
        x, high = x + im.width, max(high, im.height)
    return rows, lit(sheet.crop((0, 0, 256, y + high)))


def data(stg, db):
    d = lambda n: json.loads((stg / f'data/Data/{n}.json').read_text(encoding='utf-8'))
    b, movies = Bin('MOV1'), d('Movies')
    b.u16(len(movies))
    for m in movies:
        assert not m['Texture'], m['Id']      # every picture comes from LooseSprites/Movies
        b.str(m['Id']).u8(sum(1 << s for s in m['Seasons'] or [])).u8(m['YearModulus'] or 0).u8(m['YearRemainder'] or 0).u8(m['SheetIndex'])
        b.str(m['Title']).str(m['Description']).strs(m['Tags'])
        b.u16(len(m['CranePrizes'] or []))
        for c in m['CranePrizes'] or []:
            b.spawn(c, db)
            b.u8(c['Rarity'])
        b.u8(len(m['ClearDefaultCranePrizeGroups'] or []))
        for g in m['ClearDefaultCranePrizeGroups'] or []:
            b.u8(g)
        b.u16(len(m['Scenes']))
        for s in m['Scenes']:
            b.i8(s['Image']).str(s['Music']).str(s['Sound']).u16(s['MessageDelay']).str(s['Script']).str(s['Text']).bool(s['Shake']).str(s['ResponsePoint'])
    npcs = d('MoviesReactions')
    b.u16(len(npcs))
    for n in npcs:
        b.str(n['NPCName']).u16(len(n['Reactions']))
        for r in n['Reactions']:
            b.str(r['Tag']).str(r['Response']).strs(r['Whitelist'])
            for k in ('BeforeMovie', 'DuringMovie', 'AfterMovie'):
                s = (r['SpecialResponses'] or {}).get(k)
                b.bool(s)
                if s:
                    b.str(s['ResponsePoint']).str(s['Script']).str(s['Text'])
    con = d('Concessions')
    b.u16(len(con))
    for c in con:
        assert c['Texture'] == SNACKS, c['Name']
        b.str(c['Id']).str(c['Name']).str(c['DisplayName']).str(c['Description']).u16(c['Price']).u8(c['SpriteIndex']).strs(c['ItemTags'])
    tastes = d('ConcessionTastes')
    b.u16(len(tastes))
    for t in tastes:
        b.str(t['Name']).strs(t['LovedTags']).strs(t['LikedTags']).strs(t['DislikedTags'])
    rows = prizes(stg)[0]
    b.u16(len(rows))
    for q, x, y, w, h in rows:
        b.str(q).u16(x).u16(y).u8(w).u8(h)
    return b.bytes(), 1 + max(m['SheetIndex'] for m in movies)


def pack(staging, assets):
    stg, out, done = Path(staging), Path(assets), []

    def put(name, b):
        (out / name).write_bytes(b)
        done.append(out / name)

    def pic(name, im):
        b, note = encode(im)
        put(name, b)
        if '-v' in sys.argv:
            print(name, im.size, len(b), note)
    b, sheets = data(stg, Db(stg))
    put('movies.bin', b)
    loose = lambda n: Image.open(stg / f'art/LooseSprites/{n}.png').convert('RGBA')
    mov, posters = loose('Movies'), Image.new('RGBA', (16 * sheets, 19))
    for i in range(sheets):
        posters.paste(mov.crop((0, i * 128, 13, i * 128 + 19)), (i * 16, 0))
    pic('movieposters.stx', posters)
    pic('cranegame.stx', lit(loose('CraneGame')))
    pic('craneprizes.stx', prizes(stg)[1])
    with tempfile.TemporaryDirectory() as t:      # MovieTheater.resetLocalState changes the first tilesheet's picture and nothing else
        t = Path(t)
        m = json.loads((stg / 'maps/MovieTheater.map.json').read_text(encoding='utf-8'))
        m['tilesheets'][0]['imageSource'] = 'maptex/MovieTheaterJoja_TileSheet.png'
        (t / 'MovieTheater.map.json').write_text(json.dumps(m))
        pack_map(t / 'MovieTheater.map.json', [stg / 'maptex', stg / 'textures'], t / 'movietheater.smp', notes=[])
        assert (t / 'movietheater_t.stx').exists()
        put('movietheater_joja_t.stx', (t / 'movietheater_t.stx').read_bytes())
    return done


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if x != '-v']
    print(*pack(*(a + ['tools/staging', 'assets'][len(a):])), sep='\n')
