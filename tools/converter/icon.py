"""The icon of the converter app: a handheld with a seedling on its screen. Drawn here, not from the game."""
from PIL import Image, ImageDraw


def draw(size=512):
    im = Image.new('RGBA', (32, 32))
    d = ImageDraw.Draw(im)
    box = lambda x, y, w, h, c: d.rectangle((x, y, x + w - 1, y + h - 1), fill=c)
    d.rounded_rectangle((0, 0, 31, 31), 6, fill='#3f8f4a')
    d.rounded_rectangle((1, 1, 30, 30), 5, fill='#4aa557')
    d.rounded_rectangle((2, 8, 29, 24), 5, fill='#141a22')                  # the handheld
    d.rounded_rectangle((3, 9, 28, 23), 4, fill='#2c3745')
    box(8, 10, 16, 12, '#8fd3f4')                                          # its screen: sky, sun, soil
    box(20, 11, 3, 3, '#ffe07a')
    box(8, 18, 16, 4, '#8a5a33'); box(8, 18, 16, 1, '#a9713f')
    box(15, 13, 2, 5, '#2f7d3a')                                           # the seedling
    box(12, 13, 3, 2, '#5cc45c'); box(17, 12, 3, 2, '#5cc45c'); box(11, 12, 2, 1, '#8be08b'); box(19, 11, 1, 1, '#8be08b')
    box(5, 13, 1, 3, '#c9d5e0'); box(4, 14, 3, 1, '#c9d5e0')                # the pad and the buttons
    for x, y in ((26, 13), (26, 15), (25, 14), (27, 14)): box(x, y, 1, 1, '#c9d5e0')
    return im.resize((size, size), Image.NEAREST)
