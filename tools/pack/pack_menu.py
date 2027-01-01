"""The game menu's tables.
  worldmap.bin Data/WorldMap in its own order, texts resolved, a line per thing (menu_map.c); newlines in a text are ^:
                 R region / N alias|ids / A area|cond|x y w h|scroll / X cond|source|at (a texture over the map)
                 T tip|cond|known cond|x y w h|text|left|right|up|down
                 P cond|context|names|tiles|extended tiles|x y w h|scroll|x y w h~scroll;...
  worldmap_<season>.stx the 300x180 map, worldparts_<season>.stx the rows below it; worldisle, worldisleparts Ginger Island
  powers.bin   Data/Powers, a line per entry: id|name|description|sheet|x|y|condition (menu_game.c)
"""
import json
from pathlib import Path


def data(stg, name):
    d = json.loads((stg / f'data/Data/{name}.json').read_text(encoding='utf-8'))
    return d.get('content', d)


PARTS_H = 424   # map.png's height


def worldmap(stg, out):
    from ids import Db
    db = Db(str(stg))

    def text(s):
        if s is None: return ''
        s = '^'.join(x for x in (y.strip() for y in s.strip().split('\n')) if x)
        s = db.text(s)
        assert not any(c in s for c in '|~;\n'), s
        return s

    def rect(r): return '%d %d %d %d' % (r['x'], r['y'], r['width'], r['height']) if r else ''
    def names(p): return ','.join(p['LocationNames'] or ([p['LocationName']] if p['LocationName'] else []))
    out_ = []
    def line(*f):
        f = [x or '' for x in f]
        assert not any('|' in x or '\n' in x for x in f), f
        out_.append('|'.join(f) + '\n')
    for rid, r in data(stg, 'WorldMap').items():
        base = r['BaseTexture']
        assert len(base) == 1 and not base[0]['Condition'] and rect(base[0]['SourceRect']) == rect(base[0]['MapPixelArea']) == '0 0 300 180'
        line('R', rid)
        for k, v in r['MapNeighborIdAliases'].items(): line('N', k, v)
        for a in r['MapAreas']:
            line('A', a['Id'], a['Condition'], rect(a['PixelArea']), text(a['ScrollText']))
            for x in a['Textures']:
                if x['Texture'] == 'MOD_FARM':   # ModFarmType.WorldMapTexture; the Meadowlands' is the only one: pasted below the seasons' other parts
                    line('X', x['Condition'], '0 %d 131 61' % PARTS_H, rect(x['MapPixelArea']))
                    continue
                assert x['Texture'] == base[0]['Texture'] and x['SourceRect']['y'] >= 180, x
                line('X', x['Condition'], rect(x['SourceRect']), rect(x['MapPixelArea'] if x['MapPixelArea']['width'] else a['PixelArea']))
            for t in a['Tooltips'] or []:
                line('T', a['Id'] + '/' + t['Id'], t['Condition'], t['KnownCondition'], rect(t['PixelArea'] if t['PixelArea']['width'] else a['PixelArea']),
                     text(t['Text']), t['LeftNeighbor'], t['RightNeighbor'], t['UpNeighbor'], t['DownNeighbor'])
            for p in a['WorldPositions']:
                line('P', p['Condition'], p['LocationContext'], names(p), rect(p['TileArea']), rect(p['ExtendedTileArea']),
                     rect(p['MapPixelArea'] if p['MapPixelArea']['width'] else a['PixelArea']), text(p['ScrollText']),
                     ';'.join(rect(z['TileArea']) + '~' + text(z['ScrollText']) for z in p['ScrollTextZones'] or []))
    p = Path(out) / 'worldmap.bin'
    p.write_bytes(''.join(out_).encode('utf-8'))
    written = [p]
    from PIL import Image
    from pack_texture import encode
    for name, parts, sheet in [('worldmap_' + s, 'worldparts_' + s, 'map' + ('' if s == 'spring' else '_' + s)) for s in ('spring', 'summer', 'fall', 'winter')] \
            + [('worldisle', 'worldisleparts', 'map_island')]:
        im = Image.open(Path(stg) / f'art/LooseSprites/{sheet}.png').convert('RGBA')
        if sheet != 'map_island':
            assert im.height == PARTS_H, sheet
            ranch, both = Image.open(Path(stg) / f"art/LooseSprites/{sheet.replace('map', 'Farm_ranching_map')}.png").convert('RGBA'), Image.new('RGBA', (300, PARTS_H + 61))
            both.paste(im, (0, 0)); both.paste(ranch, (0, PARTS_H))
            im = both
        for n, box in ((name, (0, 0, 300, 180)), (parts, (0, 180, 300, im.height))):
            q = Path(out) / f'{n}.stx'
            q.write_bytes(encode(im.crop(box))[0])
            written.append(q)
    return written


def pack(stg, out):
    rows = []
    for k, v in data(stg, 'Powers').items():
        f = [k, v['DisplayName'], v['Description'] or '', v['TexturePath'].replace('\\', '/').split('/')[-1],
             str(v['TexturePosition']['x']), str(v['TexturePosition']['y']), v['UnlockedCondition'] or '']
        assert not any(c in x for x in f for c in '|\n'), k
        rows.append('|'.join(f) + '\n')
    p = Path(out) / 'powers.bin'
    p.write_bytes(''.join(rows).encode('utf-8'))
    return [p] + worldmap(stg, out)
