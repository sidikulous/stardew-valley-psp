#!/usr/bin/env python3
"""The Summit's credits (Summit.getEndSlideshow) as a table, and the sky's clouds. usage: pack_summit.py [staging_dir] [assets_dir]
  summit.bin: 'SUM1'; u8 nsheets, str8 each (art() names; "=<n>" = slime n of summit.c); u8 ncues, str8 each;
     5 x i32: the pauses after Animals, Fish, Monsters, and when the fish and the first of the trailing group start;
     u16 n, then n x { u8 sheet, u8 cue (255 none), u8 flags, u8 frames, i16 src x y w h, f32 interval x y vx vy, i32 delay,
     f32 yrange yperiod rot spin scale, str8 text } sorted by delay. x is from the screen's right edge unless F_LEFT; all in
     Stardew px on a 1920 x 1088 screen. A text is centred on x (after a line break: the text whose width counts). F_FISH: the period is random; F_NAME: the text is an object id.
  summitclouds.stx, summitbits.stx: Minigames/Clouds' pieces, the end's portrait, the cave plants, the market's sign."""
import json, struct, sys
from pathlib import Path
from PIL import Image

FLIP, PING, ABOVE, FISH, NAME, KEY = 1, 2, 4, 8, 16, 32
W, H = 1920, 1088
SMALL = {}

def stem(t): return t.replace('\\', '/').split('/')[-1]

def pack(stg, out):
    from pack_texture import pack_texture, stx_bytes
    stg, out = Path(stg), Path(out)
    data = lambda n: json.loads((stg / f'data/Data/{n}.json').read_text(encoding='utf-8'))
    size = {}
    sheets, cues, rows = [], [], []

    def sheet(n):
        if n not in sheets: sheets.append(n)
        return sheets.index(n)

    def add(sh, src, interval, frames, x, y, vx, delay, vy=0, flags=0, cue=None, yr=0, yp=0, rot=0, spin=0, scale=4, text=''):
        if cue and cue not in cues: cues.append(cue)
        rows.append((delay, len(rows), sheet(sh) if sh else 255, cues.index(cue) if cue else 255, flags, frames, src, interval, x, y, vx, vy, yr, yp, rot, spin, scale, text))

    chars = data('Characters')
    def npc(name, c, delay):
        sz = c.get('Size') or {'x': 16, 'y': 32}
        w, h = sz.get('x', sz.get('X')), sz.get('y', sz.get('Y'))
        add('chr_' + stem(c.get('TextureName') or name), (0, h * 3, w, h), 90, 4, 0, H * 0.4 + (32 - h) * 4, -3, delay)
    num = 0
    for k, c in chars.items():
        if c['EndSlideShow'] == 1: npc(k, c, num); num += 500
    for i in range(4): add('summitbits', (166, 160, 122, 28), 900, 1, 488 * i, H * 0.5 - 392, -3, 2000)
    add('Cursors', (324, 1936, 12, 20), 90, 4, 0, H * 0.4 + 192, -4, 14000, cue='dogWhining')
    add('cursors2', (43, 80, 51, 56), 90, 1, W / 2 - W, H, -1, 27000, vy=-4, cue='trashbear', flags=ABOVE)
    num += 4000
    num2 = num
    for k, c in chars.items():
        if c['EndSlideShow'] == 2: npc(k, c, num); num += 500
    num += 5000
    animals_ms = num - num2 + 22000
    num2 = num
    packed = {p.stem for p in out.glob('*.stx*')}
    def animal(t): return 'anm_' + stem(t)
    for k, a in data('FarmAnimals').items():
        if not a['ShowInSummitCredits']: continue
        w, h = a['SpriteWidth'], a['SpriteHeight']
        y = int(H * 0.5 - h * 4)
        add(animal(a['Texture']), (0, h, w, h), 120, 4, 0, y, -3, num, flags=FLIP)
        n3, n4 = w * 4, 4 if w > 16 else 0
        if a['BabyTexture'] and a['BabyTexture'] != a['Texture']:
            for i in (1, 2): add(animal(a['BabyTexture']), (0, h, w, h), 90, 4, (w + 2 + n4) * i * 4, y, -3, num, flags=FLIP)
            n3 += (w + 2 + n4) * 8
        add(None, (0, 0, 0, 0), 120, 1, n3 // 2, int(H * 0.5 + 12), -3, num, flags=KEY, text=stem(a['DisplayName'].strip('[]').split(' ')[1]))
        num += 2000 + n4 * 300
    crit = lambda src, iv, f, y, vx, d, **k: add('critters', src, iv, f, 0, H * 0.5 + y, vx, d, **k)
    crit((64, 192, 32, 32), 90, 6, 112, -4, 45000, flags=FLIP)
    crit((128, 160, 32, 32), 90, 6, 112, -4, 47000, flags=FLIP)
    crit((128, 224, 32, 32), 90, 6, 112, -4, 48000, flags=FLIP)
    crit((32, 160, 32, 32), 90, 3, -320, -4, 49000)
    crit((32, 160, 32, 32), 90, 3, -288, -4, 49500, flags=PING)
    crit((34, 98, 32, 32), 90, 3, -352, -4, 50000, flags=PING)
    crit((0, 32, 32, 32), 90, 4, -352, -4, 50500, flags=PING)
    for (x, y, f), dy, d in (((128, 96, 4), -352, 55000), ((192, 96, 4), -358.4, 55300), ((256, 96, 4), -345.6, 55600), ((0, 128, 3), -352, 57000),
                             ((48, 144, 3), -358.4, 57300), ((96, 144, 3), -345.6, 57600), ((192, 288, 4), -345.6, 58000), ((128, 288, 4), -358.4, 58300)):
        crit((x, y, 16, 16), 90, f, dy, -4, d, flags=PING, yr=8, yp=3000)
    crit((0, 224, 16, 16), 90, 5, 176, -3, 54000, flags=FLIP)
    crit((0, 240, 16, 16), 90, 5, 176, -3, 55000, flags=FLIP)
    t1 = 'temporary_sprites_1'
    add(t1, (67, 190, 24, 51), 90, 3, W / 2 - W, H, -3, 68000, vy=-4, rot=-0.19634954, flags=PING | ABOVE)
    add(t1, (0, 0, 57, 70), 150, 2, W / 2 - W, H, -3, 69000, vy=-4, rot=-0.19634954, flags=ABOVE)
    fish_ms = num - num2 + 18000
    num += 6000
    num2 = num
    low = lambda sh, src, y, d, iv=900, f=1, flags=0, vx=-3, **k: add(sh, src, iv, f, 0, H * 0.5 + 240 - y, vx, d, flags=flags, **k)
    for d in (70000, 86000, 91000): low(t1, (257, 98, 182, 18), 72, d, flags=FLIP)
    low(t1, (140, 78, 28, 38), 152, 102000, 250, 2, FLIP)
    low(t1, (257, 98, 182, 18), 72, 75000, flags=FLIP)
    for d in (82000, 80000, 84000): low('AquariumFish', (0, 287, 47, 14), 56, d, flags=FLIP)
    low(t1, (132, 20, 8, 8), 48, 81500, flags=FLIP, yr=21, yp=5000)
    low(t1, (140, 20, 8, 8), 48, 83500, flags=FLIP, yr=21, yp=5000)
    aq = data('AquariumFish')
    n6 = 0
    for k in data('Fish'):
        if k not in aq: continue
        f = aq[k].split('/')
        assert len(f) < 7 or not f[6], k
        i = int(f[0])
        y = int(H * 0.53 - n6 * 128)
        add('AquariumFish', (24 * i % 480, 24 * i // 480 * 48, 24, 24), 9999, 1, 192, y, -3, num, flags=FLIP | FISH, yr=4, yp=1500)
        add(None, (0, 0, 0, 0), 9999, 1, 240, y + 80, -3, num, flags=NAME, text=k)
        n6 += 1
        if n6 == 4: num += 2000; n6 = 0
    add('projectiles', (64, 0, 16, 16), 909, 1, 0, H * 0.5 - 352, -6, 123000, spin=-0.1)
    add('projectiles', (64, 0, 16, 16), 909, 1, 0, H * 0.5 - 339.2, -6, 123300, spin=-0.1)
    for i in range(4):   # Cursors 0,1452 640x69: two halves, the sheet's pages end at 512
        for sx, w in ((0, 512), (512, 128)) if i < 3 else ((0, 300),):
            add('Cursors', (sx, 1452, w, 69), 900, 1, 2564 * i + sx * 4, H * 0.5 - 392, -3, 108000)
    b, g = 'bushes', 'grass'
    big, tall, dark, wide = (0, 0, 31, 29), (65, 0, 31, 29), (96, 90, 31, 29), (0, 176, 104, 29)
    for src, y, d in ((big, 116, 110000), (tall, 116, 115000), (dark, 116, 118000), (wide, 116, 121000), ((32, 320, 32, 23), 92, 124000), ((31, 58, 67, 23), 92, 127000),
                      ((0, 98, 32, 23), 92, 132000), ((49, 131, 47, 29), 116, 137000), (big, 116, 149000), (tall, 116, 151000), (dark, 116, 154000), (wide, 116, 156000)):
        low(b, src, y, d)
    for y, d in ((0, 113000), (20, 116000), (40, 119000), (60, 126000), (120, 129000), (100, 134000), (120, 139000), (0, 155000), (20, 152500), (40, 158000)): low(g, (0, y, 44, 13), 52, d)
    low('summitbits', (166, 136, 48, 21), 84, 142000)
    low('summitbits', (214, 136, 48, 21), 84, 146000)
    add(t1, (2, 123, 19, 24), 90, 4, 0, H * 0.5 - 352, -4, 145000, flags=FLIP, yr=8, yp=2500)
    add(t1, (2, 123, 19, 24), 100, 4, 0, H * 0.5 - 358.4, -4, 142500, flags=FLIP, yr=8, yp=2000)
    monsters_ms = num - num2 + 19000
    num += 6000
    special = {}
    for ks, v in ((('Grub', 'Lava Crab', 'Rock Crab', 'Iridium Crab', 'Stone Golem', 'Magma Duggy', 'Fly', 'Duggy', 'Wilderness Golem'), dict(h=24, at=4)), (('Dust Spirit', 'False Magma Cap'), dict(h=24)),
                  (('Pepper Rex',), dict(w=32, h=32)), (('Lava Lurk',), dict(at=4, ping=True)), (('Magma Sprite', 'Magma Sparker'), dict(n=7, at=7)), (('Big Slime',), dict(w=32, h=32, dy=64)),
                  (('Blue Squid',), dict(w=24, h=24, n=5)), (('Spider',), dict(w=32, h=32, n=2)), (('Serpent',), dict(w=32, h=32, n=5)), (('Putrid Ghost', 'Carbon Ghost', 'Ghost', 'Dwarvish Sentry', 'Spiker'), dict(n=1)),
                  (('Mummy', 'Skeleton Mage', 'Skeleton'), dict(h=32, at=4))):
        for k in ks: special[k] = v
    skip = {'Fireball', 'Skeleton Warrior', 'Frog', 'Crow', 'Frost Bat', 'Shadow Brute', 'Frost Jelly', 'Tiger Slime', 'Iridium Bat', 'Cat', 'Shadow Shaman', 'Shadow Sniper', 'Royal Serpent', 'Iridium Slime', 'Sludge', 'Lava Bat'}
    def mon(tex, w, h, at, n, x, y, d, ping=False, cut=0):
        png = Image.open(stg / 'art/Characters/Monsters' / f'{tex}.png')
        add('mon_' + tex.lower().replace(' ', '_'), (w * at % png.width, w * at // png.width * h + cut, w, h - cut), 100, n, x, y, -3, d,
            flags=FLIP | (PING if ping else 0), yr=16 if n == 1 else 0, yp=3000 if n == 1 else 0)
    def label(text, x, key=False): add(None, (0, 0, 0, 0), 100, 1, x, H * 0.5, -3, num, flags=KEY if key else 0, text=text)
    for k, v in data('Monsters').items():
        if k in skip: continue
        if k == 'Shadow Guy':
            mon('Shadow Brute', 16, 32, 4, 4, 192, H * 0.5 - 144, num)
            mon('Shadow Shaman', 16, 24, 4, 4, 96, H * 0.5 - 112, num)
            mon('Shadow Sniper', 32, 32, 4, 4, 288, H * 0.5 - 144, num)
            label('UI:EndCredit_ShadowPeople\n' + v.split('/')[14], 128 + 64, True)
        elif k == 'Bat':
            mon('Frost Bat', 16, 24, 0, 4, 192, H * 0.5 - 112, num)
            mon('Lava Bat', 16, 24, 0, 4, 96, H * 0.5 - 112, num)
            mon('Iridium Bat', 16, 24, 0, 4, 288, H * 0.5 - 112, num)
            label('UI:EndCredit_Bats\n' + v.split('/')[14], 128 + 32, True)
        elif k == 'Green Slime':
            for i, (x, y) in enumerate(((128, -96), (32, -96), (224, -96), (176, -224), (80, -224))):
                add(f'={i}', (0, 0, 16, 32), 100, 4, x, H * 0.5 + y, -3, num)
            label('UI:EndCredit_Slimes\n' + v.split('/')[14], 192 + 32, True)
        else:
            s = special.get(k, {})
            w, h, n = s.get('w', 16), s.get('h', 24 if 'Bat' in k or 'Ghost' in k else 16), s.get('n', 4)
            y = H * 0.5 - h * 4 - 16 + s.get('dy', 0)
            if k == 'Big Slime': add('=5', (0, 0, 32, 32), 100, 4, 192, y, -3, num)
            else:
                assert (stg / 'art/Characters/Monsters' / f'{k}.png').exists(), k
                mon(k, w, h, s.get('at', 0), n, 192, y, num, s.get('ping', False), 1)
            label(v.split('/')[14], 192 + w * 2)
        num += 1500
    out_b = bytearray(b'SUM1')
    st = lambda s: bytes([len(s.encode())]) + s.encode()
    out_b += bytes([len(sheets)]) + b''.join(map(st, sheets)) + bytes([len(cues)]) + b''.join(map(st, cues))
    out_b += struct.pack('<5i', animals_ms, fish_ms, monsters_ms, num2, 0)
    rows.sort(key=lambda r: (r[0], r[1]))
    out_b += struct.pack('<H', len(rows))
    for d, _, sh, cue, flags, frames, src, iv, x, y, vx, vy, yr, yp, rot, spin, scale, text in rows:
        out_b += struct.pack('<4B4h5fi5f', sh, cue, flags, frames, *src, iv, x, y, vx, vy, d, yr, yp, rot, spin, scale) + st(text)
    (out / 'summit.bin').write_bytes(out_b)
    cl = Image.open(stg / 'art/Minigames/Clouds.png').convert('RGBA')
    a, c = Image.new('RGBA', (512, 512)), Image.new('RGBA', (512, 188))
    a.paste(cl.crop((0, 0, 512, 340)), (0, 0))
    a.paste(cl.crop((0, 554, 164, 696)), (0, 344))
    a.paste(cl.crop((390, 543, 512, 696)), (166, 344))
    a.paste(cl.crop((390, 696, 512, 849)), (290, 344))
    c.paste(cl.crop((0, 707, 164, 849)), (0, 0))
    c2 = Image.new('RGBA', (512, 340))
    c2.paste(c, (0, 0))
    # left hill of fall, of winter, right hill of winter
    c2.paste(cl.crop((0, 860, 164, 1002)), (0, 192)) if cl.height >= 1002 else None
    c2.paste(cl.crop((390, 849, 512, 1002)), (290, 0))
    c2.paste(Image.open(stg / 'art/TerrainFeatures/upperCavePlants.png').convert('RGBA').crop((0, 0, 48, 21)), (166, 136))
    c2.paste(Image.open(stg / 'art/TerrainFeatures/upperCavePlants.png').convert('RGBA').crop((96, 0, 144, 21)), (214, 136))
    c2.paste(Image.open(stg / 'maptex/night_market_tilesheet_objects.png').convert('RGBA').crop((586, 119, 708, 147)), (166, 160))
    c2.paste(cl.crop((210, 842, 348, 972)), (290, 160))
    c2.paste((255, 255, 255, 255), (500, 330, 504, 334))
    menu = stg / 'art/Maps/MenuTilesUncolored.png'                               # what flickers over the cursed sky
    pack_texture(menu, out)
    (out / 'summitclouds.stx').write_bytes(stx_bytes(a))
    (out / 'summitbits.stx').write_bytes(stx_bytes(c2))
    print(f'summit.bin: {len(rows)} sprites, {len(sheets)} sheets, pauses {animals_ms} {fish_ms} {monsters_ms}')
    missing = [s for s in sheets if s[0] != '=' and not (out / f'{s}.stx').exists() and not (out / f'{s}.stxi').exists()]
    if missing: print('[pack_summit] not packed:', missing, file=sys.stderr)
    return [out / 'summit.bin', out / 'summitclouds.stx', out / 'summitbits.stx']

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    pack(sys.argv[1] if len(sys.argv) > 1 else root / 'tools/staging', sys.argv[2] if len(sys.argv) > 2 else root / 'assets')
