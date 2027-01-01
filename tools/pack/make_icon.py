#!/usr/bin/env python3
"""make_icon.py: makes the icon of the game for the PSP menu (ICON0, 144 x 80) from the title screen in your copy of the game.

  python3 tools/pack/make_icon.py [staging_dir]     writes icon0.png to the staging folder. tools/convert.py puts it into EBOOT.PBP"""
import sys
from pathlib import Path
from PIL import Image

W, H = 144, 80          # the size that the PSP menu shows
SIGN = 130, 61          # the size of the title sign in the icon


def icon(stg):
    cur = Image.open(stg / 'textures/Cursors.png').convert('RGBA')
    title = Image.open(stg / 'art/Minigames/TitleButtons.png').convert('RGBA')
    im = cur.crop((703, 1972, 704, 2176)).resize((W, H), Image.LANCZOS)              # the sky, without its dark upper part
    for y, top in ((886, 38), (737, 50)):                                            # the far hills, then the near hills
        hills = cur.crop((0, y, 512, y + 148)).resize((205, 59), Image.LANCZOS)
        im.alpha_composite(hills.crop((0, 0, W, H - top)), (0, top))
    im.alpha_composite(title.crop((0, 0, 400, 187)).resize(SIGN, Image.LANCZOS), ((W - SIGN[0]) // 2, 3))
    return im.convert('RGB')


if __name__ == '__main__':
    staging = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / 'tools/staging'
    icon(staging).save(staging / 'icon0.png', optimize=True)
