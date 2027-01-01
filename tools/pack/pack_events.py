#!/usr/bin/env python3
"""Data/Events/*, Data/Festivals/* and the bits of Data/Characters + Data/PassiveFestivals the event engine needs
-> assets/events.bin, read one table at a time by src/game/events/event.c (nothing stays resident but the table index).

  "EVT1" | u32 ntables | ntables x { char name[32], u32 nent, u32 first }
         | nent_total x { u32 key, u32 value }   (file offsets of NUL-terminated UTF-8 texts)
         | texts
Tables, entries in the JSON's own order (Dictionary order: checkForEvents takes the first match):
  "Events/<Location>"   every Data/Events/<Location>.json
  "Festivals/<id>"      every Data/Festivals/<id>.json (FestivalDates too)
  "Characters"          name -> "festivalIndex kissFrame kissFacingRight canDance(-1 null)|WinterStarParticipant|HomeRegion|gift;gift..."
                        (gift = Condition`ItemId`RandomItemId,..`MinStack`MaxStack`Quality), every Data/Characters entry, in its order
  "Scripts"             name -> an event the code starts itself (event_play_script)
  "PassiveFestivals"    id -> "season startDay endDay startTime|Condition|Map>Replacement;..."
  "EventSheets"         stem -> "<w> <h>" of every character sheet only events use (addTemporaryActor, Junimo,
                        LeahEx, the golem): packed as chr_<stem, '/' -> '_'>.stx next to the villagers' own
Also packs the loose sheets events draw from (temporary_sprites_1, Maps/Festivals) when they are staged.
usage: pack_events.py [staging_dir] [assets_dir]"""
import json, re, struct, sys
from pathlib import Path



def tables(stg):
    d = Path(stg) / 'data/Data'
    for f in sorted((d / 'Events').glob('*.json')):
        yield 'Events/' + f.stem, json.loads(f.read_text(encoding='utf-8'))
    for f in sorted((d / 'Festivals').glob('*.json')):
        yield 'Festivals/' + f.stem, json.loads(f.read_text(encoding='utf-8'))
    chars = json.loads((d / 'Characters.json').read_text(encoding='utf-8'))
    t = {}
    for name, c in chars.items():
        gifts = ';'.join(f"{g.get('Condition') or ''}`{g.get('ItemId') or ''}`{','.join(g.get('RandomItemId') or [])}"
                         f"`{g.get('MinStack', -1)}`{g.get('MaxStack', -1)}`{g.get('Quality', -1)}" for g in (c.get('WinterStarGifts') or []))
        t[name] = f"{c.get('FestivalVanillaActorIndex', -1)} {c.get('KissSpriteIndex', 28)} {int(bool(c.get('KissSpriteFacingRight', True)))}" \
                  f" {-1 if c.get('FlowerDanceCanDance') is None else int(bool(c['FlowerDanceCanDance']))}" \
                  f"|{c.get('WinterStarParticipant') or ''}|{c.get('HomeRegion') or ''}|{gifts}"
    yield 'Characters', t
    one = json.loads((Path(stg) / 'data/Strings/1_6_Strings.json').read_text(encoding='utf-8'))
    more = json.loads((d / 'ExtraDialogue.json').read_text(encoding='utf-8'))
    yield 'Scripts', {'ForestPylonEvent': one['ForestPylonEvent'],     # events the code starts from a string
                      **{k: more[k] for k in ('SkullCavern_100_event', 'SkullCavern_100_event_honorable')}}
    for name in ('Movies', 'Concessions'):   # what the cinema's sprites need: the sheet index
        yield name, {m['Id']: str(m.get('SheetIndex', m.get('SpriteIndex'))) for m in json.loads((d / f'{name}.json').read_text(encoding='utf-8'))}
    pf = json.loads((d / 'PassiveFestivals.json').read_text(encoding='utf-8'))
    yield 'PassiveFestivals', {k: f"{v['Season']} {v['StartDay']} {v['EndDay']} {v['StartTime']}|{v.get('Condition') or ''}|"
                                  + ';'.join(f'{a}>{b}' for a, b in (v.get('MapReplacements') or {}).items())
                               for k, v in pf.items()}


def event_sheets(stg):
    """stem -> png of every Characters sheet an event script or the engine's special actors load"""
    d, art = Path(stg) / 'data/Data', Path(stg) / 'art/Characters'
    want = {'Junimo', 'LeahExMale', 'LeahExFemale', 'Monsters/Wilderness Golem', 'Gourmand', 'SafariGuy', 'TrashBear'}
    scripts = []
    for f in list((d / 'Events').glob('*.json')) + list((d / 'Festivals').glob('*.json')):
        scripts += [v for v in json.loads(f.read_text(encoding='utf-8')).values() if isinstance(v, str)]
    for s in scripts:
        for c in s.split('/'):
            a = [x.strip('"') for x in re.findall(r'"[^"]*"|\S+', c.strip())]
            if len(a) < 2 or a[0].lower() != 'addtemporaryactor':
                continue
            kind = a[8].lower() if len(a) > 8 else 'character'
            sub = {'animal': 'Animals/', 'monster': 'Monsters/'}.get(kind, '')
            want.add(sub + a[1])
    got = {}
    for stem in sorted(want):
        for cand in (stem, stem.replace('_', ' ')):
            png = (Path(stg) / 'art' / cand).with_suffix('.png') if cand.startswith('Animals/') else (art / cand).with_suffix('.png')
            if png.exists():
                got[cand] = png
                break
    return got


def pack(stg, out):
    out = Path(out)
    tabs = [(n, [(k, v) for k, v in t.items() if isinstance(v, str)]) for n, t in tables(stg)]
    es = event_sheets(stg)
    if es:
        from PIL import Image
        sizes = {}
        for stem, png in es.items():
            with Image.open(png) as im:
                sizes[stem] = f'{im.width} {im.height}'
        for fp in (Path(stg) / 'maptex/Festivals.png', Path(stg) / 'art/Maps/Festivals.png'):   # the festival props' sheet
            with Image.open(fp) as im:
                sizes['Maps/Festivals'] = f'{im.width} {im.height}'
            break
        tabs.append(('EventSheets', list(sizes.items())))
    for n, _ in tabs:
        assert len(n.encode()) < 32, n
    head = 8 + 40 * len(tabs)
    nent = sum(len(e) for _, e in tabs)
    pool, where, at = bytearray(), {}, head + 8 * nent

    def text(s):
        if s not in where:
            where[s] = at + len(pool)
            pool.extend(s.encode('utf-8') + b'\0')
        return where[s]
    body, ents, first = bytearray(b'EVT1' + struct.pack('<I', len(tabs))), bytearray(), 0
    for n, e in tabs:
        body += n.encode().ljust(32, b'\0') + struct.pack('<II', len(e), first)
        first += len(e)
        for k, v in e:
            ents += struct.pack('<II', text(k), text(v))
    (out / 'events.bin').write_bytes(bytes(body + ents + pool))
    written = [out / 'events.bin']
    written += sheets(stg, out)
    if es:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from pack_texture import stx_bytes, PAGE
        from PIL import Image
        for stem, png in es.items():
            im = Image.open(png).convert('RGBA')
            assert im.width <= PAGE and im.height <= PAGE, png
            p = out / ('chr_' + stem.replace('/', '_') + '.stx')
            p.write_bytes(stx_bytes(im))
            written.append(p)
    return written


def sheets(stg, out):
    """the loose sheets only events draw from"""
    from pack_texture import pack_texture
    got = []
    for p in (Path(stg) / 'art/LooseSprites/temporary_sprites_1.png', Path(stg) / 'art/TileSheets/critters.png', Path(stg) / 'maptex/Festivals.png'):
        got += pack_texture(p, out, p.with_name(p.name.removesuffix('.png') + '.meta.json'))
    return got


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    stg = Path(sys.argv[1]) if len(sys.argv) > 1 else root / 'tools/staging'
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else root / 'assets'
    for w in pack(stg, out):
        print(w)
