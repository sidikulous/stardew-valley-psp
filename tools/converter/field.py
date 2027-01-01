"""The small farm at the top of the converter's window. It shows how far the work is: ploughed soil, seeds, growing plants, the harvest.
All of it is drawn here, nothing is from the game.   python3 tools/converter/field.py FILE.png shows all seasons and states"""
import math, sys
from PIL import Image, ImageDraw

W, H, GROUND = 208, 42, 30                      # each pixel is 4 x 4 on the screen; the soil begins at GROUND
PLOTS = 16
SEASONS = 'spring', 'summer', 'fall', 'winter'
#          sky above, sky below, far hills, near hills, grass, soil, furrow, leaf, dark leaf
LOOK = {'spring': ('#8fd0f0', '#e4f6ee', '#a9d6b8', '#7fc07a', '#5fa84f', '#8a5a3a', '#6d432a', '#58b04a', '#2f7d3a'),
        'summer': ('#58b8ee', '#d9f3f7', '#93cda6', '#63b25a', '#4c9c3f', '#96623b', '#76482a', '#46a33d', '#236f33'),
        'fall': ('#f0b27c', '#fbe6c4', '#dda06a', '#c9803f', '#b5762f', '#7d4c30', '#5f3622', '#8a9a3a', '#5f6d26'),
        'winter': ('#a9c8ea', '#eef5fc', '#c9dbee', '#e6eff8', '#f7fbff', '#cfdcea', '#aebfd3', '#3c8a62', '#1f5f48')}
FRUIT = {'spring': ('#e0467c', '#f6d04d', '#f4f4f8'), 'summer': ('#e23b32', '#f3b61f', '#5a62d6'), 'fall': ('#ee7a1c', '#8c3fa8', '#d63a2c'), 'winter': ('#f04a4a', '#ffd84a', '#57b7ff')}
HEN = ('......RR..', '.....WWR..', 'W....WKWY.', 'WW...WWW..', 'WWWWWWWW..', '.WSWWWWW..', '.WWSSWW...', '..WWWW....'), ('..........', '..........', 'W.........', 'WW........', 'WWWWWWWW..', '.WSWWWWWW.', '.WWSSWWKWY', '..WWWW..RR')
BROWN = {'W': '#a8643a', 'S': '#7f4526'}          # the hen in the snow
INK = {'R': '#d8362f', 'W': '#fffdf6', 'K': '#2b2118', 'Y': '#f0a01e', 'S': '#dccfb6'}


def rgb(c): return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, t):
    t = max(0, min(1, t))
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def draw(season, state, part=0.0, now=0.0):
    """state: 0 nothing selected, 1 one folder, 2 both, 3 at work, 4 done, -1 failed. part: how much of the work is done. now: seconds, for what moves"""
    above, below, far, near, grass, soil, furrow, leaf, dark = map(rgb, LOOK[season])
    day = {3: part, 4: 1}.get(state, .22)
    if day > .6: above, below = mix(above, (92, 88, 160), (day - .6) * 1.7), mix(below, (255, 186, 120), (day - .6) * 2.3)
    if state == -1: above, below, far, near = (mix(c, (112, 122, 138), k) for c, k in ((above, .75), (below, .6), (far, .5), (near, .35)))
    im = Image.new('RGB', (W, H))
    d = ImageDraw.Draw(im)
    for y in range(GROUND): d.line((0, y, W, y), mix(above, below, (y // 3 * 3) / GROUND))
    if state != -1:                             # the sun crosses the part of the sky without the title
        x, y = 133 + day * 58, 21 - 17 * math.sin(math.pi * (.12 + .8 * day))
        d.ellipse((x, y, x + 9, y + 9), (255, 214, 92) if day < .8 else (255, 150, 80))
    for i, (at, y, speed) in enumerate(((30, 5, 1.6), (104, 9, 1.0), (171, 4, 1.3))):
        x = (at + now * speed) % (W + 40) - 30
        c = (150, 158, 172) if state == -1 else mix((255, 255, 255), below, .15)
        for a, b, w, h in ((0, 3, 22, 4), (4, 0, 9, 7), (11, 1, 7, 6)): d.rectangle((x + a, y + b, x + a + w - 1, y + b + h - 1), c)
    for x in range(W):
        d.line((x, 21 - 5 * math.sin(x / 23 + 1) - 2 * math.sin(x / 9), x, GROUND), far)
        d.line((x, 26 - 3 * math.sin(x / 17 + 4), x, GROUND), near)
    d.rectangle((0, GROUND - 2, W, H), grass)
    if state:
        d.rectangle((6, GROUND, W - 7, GROUND + 5), soil)
        for i in range(PLOTS):
            x = 8 + i * 12
            d.line((x, GROUND + 3, x + 9, GROUND + 3), furrow)
            d.line((x + 1, GROUND + 1, x + 8, GROUND + 1), mix(soil, furrow, .4))
    else:                                       # still wild
        for i in range(24):
            x = (i * 53 + 11) % (W - 6)
            d.line((x, GROUND + i % 7, x, GROUND + i % 7 + 1), dark); d.point((x + 1, GROUND + i % 7), dark)
    if state == 2 or state >= 3:
        for i in range(PLOTS):
            x, y = 12 + i * 12, GROUND + 1
            grown = {2: 0, 4: 1}.get(state, max(0, min(1, (part - .45 * i / PLOTS) / .52)))
            fruit = rgb(FRUIT[season][i % 3])
            stage = int(grown * 5)
            if stage == 0: d.point(((x - 1, y), (x + 2, y + 1)), fruit)
            elif season == 'winter':            # firs, and in the end their lights
                for k in range(1 + 2 * stage): d.line((x - (2 * stage - k) // 2 - 0, y - k, x + (2 * stage - k) // 2, y - k), dark if k % 3 else leaf)
                if stage >= 5:
                    for k, (a, b) in enumerate(((0, 11), (-1, 8), (2, 6), (-3, 3), (1, 2))): d.point((x + a, y - b), rgb(FRUIT['winter'][(k + i + int(now * 2)) % 3]))
            else:
                h = (0, 2, 4, 7, 9, 10)[stage]
                d.line((x, y, x, y - h), dark)
                for k in range(1, h, 2): d.line((x - min(3, 1 + (h - k) // 2), y - k, x + min(3, 1 + (h - k) // 2), y - k), leaf); d.point((x - 1 + k % 3, y - k), dark)
                if stage >= 4:
                    for a, b in ((-3, 3), (2, 5), (-1, 8))[:3 if stage == 5 else 1]: d.rectangle((x + a, y - b, x + a + 1, y - b + 1), fruit); d.point((x + a, y - b), mix(fruit, (255, 255, 255), .55))
    # the hen follows the work
    walk = 14 + part * (W - 44) if state == 3 else W - 32 if state == 4 else 22 + 14 * math.sin(now * .35)
    left = state in (0, 1, 2, -1) and math.cos(now * .35) < 0
    pose = HEN[state != 4 and int(now * 1.3) % 4 == 3]
    top = H - 10 - (state == 4 and int(now * 4) % 4 == 0) * 2
    for y, row in enumerate(pose):
        for x, c in enumerate(reversed(row) if left else row):
            if c != '.': d.point((walk + x, top + y), BROWN.get(c, INK[c]) if season == 'winter' else INK[c])
    if state != 4 or int(now * 4) % 4: d.point(((walk + 4, top + 8), (walk + 6 - int(now * 4) % 2, top + 8)), INK['Y'])
    if state == -1:
        for i in range(60): x, y = (i * 37 - now * 14) % W, (i * 23 + now * 46) % H; d.line((x, y, x - 1, y + 2), (176, 198, 222))
    elif season == 'winter':
        for i in range(34): d.point(((i * 47 + 5 * math.sin(now + i)) % W, (i * 29 + now * 5) % GROUND), (255, 255, 255))
    if state == 4:
        for i in range(9):
            if (int(now * 3) + i) % 3 == 0: x, y = (i * 61 + 17) % (W - 8) + 4, 17 + i * 7 % 11; d.line((x - 1, y, x + 1, y), (255, 244, 170)); d.line((x, y - 1, x, y + 1), (255, 244, 170))
    return im


if __name__ == '__main__':
    states = (0, 0), (1, 0), (2, 0), (3, .3), (3, .62), (3, .9), (4, 1), (-1, .5)
    o = Image.new('RGB', (4 * (W * 2 + 8), len(states) * (H * 2 + 8)), 'white')
    for a, s in enumerate(SEASONS):
        for b, (state, part) in enumerate(states): o.paste(draw(s, state, part, 3.1 + b).resize((W * 2, H * 2), Image.NEAREST), (a * (W * 2 + 8), b * (H * 2 + 8)))
    o.save(sys.argv[1])
