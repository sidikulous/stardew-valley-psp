#!/usr/bin/env python3
"""Single-page sub-sheets cut from staging PNGs (pack_texture.encode).

  scythe.stx  = weapons.png 16x16 cell of Data/Weapons["47"].SpriteIndex (128px sheet, 8 cells/row).
  obj2crops.stx = Objects_2.png crop (0,160,128,16): sprite indices 80-87, the 1.6 crops + seeds
                (Carrot, SummerSquash, Broccoli, Powdermelon, then their seeds); cell i = SpriteIndex 80+i.
                A few KB instead of the full sheet.
  qstars.stx  = Cursors.png crop (338,392,16,16): Object.drawInMenu quality stars, 8x8 each, local coords
                silver (0,8), gold (8,8), iridium (8,0); (0,0) is blank. Keeps the 704x2256 sheet off the PSP.
  binlid.stx  = Cursors.png crop (134,226,30,25): ShippingBin lid, closed frame (TAS frame 0, paused).
                Drawn at bin tile + (2,-23) px, i.e. ((tileX, tileY-1)*16 + (2,-7)), over shipping_bin.stx.
  hudmsg.stx  = Cursors.png crop (293,360,36,24): HUDMessage.draw box: icon cell (293,360,26,24), stretch
                column (319,360,1,24) at local x 26, end cap (323,360,6,24) at local x 30.
  hudmsg_hi.stx = Cursors.png crop (163,399,26,24): HUDMessage icon cell for items selling > 500g.
  huderr.stx  = Cursors.png crop (268,470,16,16): HUDMessage error_type (3) icon.
  hudfood.stx = Cursors.png crop (0,411,32,16): HUDMessage stamina_type (4) and health_type (5) icons.
  canmeter.stx = Cursors.png crop (297,420,14,5): WateringCan.drawInMenu water-meter frame.
  placetile.stx = Cursors.png crop (194,388,32,16): Object.drawPlacementBounds square, can place (0,0) /
                can't (16,0), 16x16 each, pre-coloured (drawn Color.White).
  energy.stx  = Cursors.png crop (256,408,12,56): Game1.drawHUD stamina bar frame, local top cap "E"
                (0,0,12,16) [src 256,408], middle (0,16,12,16) [256,424] stretched, bottom cap (0,40,12,16)
                [256,448].
  slot.stx / slot_sel.stx = MenuTiles.png standard tiles 10 (128,128) / 56 (0,896), 64x64 each (4x art):
                Toolbar.draw slot (CurrentToolIndex == i ? 56 : 10); drawn at 0.25 (one texel per 4x4 block).
  tinydigits.stx = Cursors.png crop (368,56,50,7): Utility.drawTinyDigits digit strip, digit d at local (d*5,0,5,7)
                (src (368 + d*5, 56, 5, 7)); white with a black outline. Item.DrawMenuIcons stack counts.
  menubox.stx = MenuTiles.png at a quarter (64x288): 16x16 tiles, 4 a row (tile t at (t%4*16, t/4*16)); drawTextureBox's
                box at (0,64), 15x15.
  cursor44.stx = Cursors.png crop (0,16,16,16): IClickableMenu.drawMouse cursor 44 (snappyMenus && gamepadControls),
                getSourceRectForStandardTileSheet(mouseCursors, 44, 16, 16) on the 704-wide sheet: the gamepad hand.

usage: recut.py [staging_dir] [assets_dir]   (missing inputs are skipped)
"""
import json, sys, tempfile
from pathlib import Path
from PIL import Image
from pack_texture import encode, pack_texture, picture

SCYTHE_ID = '47'
QSTARS_BOX = (338, 392, 354, 408)
BINLID_BOX = (134, 226, 524, 251)   # 13 frames, ShippingBin.initLid
OBJ2_CROPS_BOX = (0, 160, 128, 176)
HUDMSG_BOX = (293, 360, 329, 384)
HUDMSG_HI_BOX = (163, 399, 189, 423)
HUDERR_BOX = (268, 470, 284, 486)
HUDFOOD_BOX = (0, 411, 32, 427)
CANMETER_BOX = (297, 420, 311, 425)
PLACETILE_BOX = (194, 388, 226, 404)
ENERGY_BOX = (256, 408, 268, 464)
SLOT_BOX = (128, 128, 192, 192)
SLOT_SEL_BOX = (0, 896, 64, 960)
TINYDIGITS_BOX = (368, 56, 418, 63)
CURSOR44_BOX = (0, 16, 16, 32)
MENUBOX_BOX = (0, 0, 256, 1152)   # all of Maps/MenuTiles; 4x art, so it is kept at a quarter


def scythe_box(idx):
    return (idx % 8 * 16, idx // 8 * 16, idx % 8 * 16 + 16, idx // 8 * 16 + 16)


def recut(stg, out):
    stg, out = Path(stg), Path(out)
    jobs = []
    wj = stg / 'data/weapons.json'
    jobs.append(('scythe.stx', 'weapons.png', scythe_box(json.loads(wj.read_text(encoding='utf-8'))[SCYTHE_ID]['SpriteIndex'])))
    jobs.append(('obj2crops.stx', 'Objects_2.png', OBJ2_CROPS_BOX))
    jobs.append(('qstars.stx', 'Cursors.png', QSTARS_BOX))
    jobs.append(('binlid.stx', 'Cursors.png', BINLID_BOX))
    jobs.append(('hudmsg.stx', 'Cursors.png', HUDMSG_BOX))
    jobs.append(('hudmsg_hi.stx', 'Cursors.png', HUDMSG_HI_BOX))
    jobs.append(('huderr.stx', 'Cursors.png', HUDERR_BOX))
    jobs.append(('hudfood.stx', 'Cursors.png', HUDFOOD_BOX))
    jobs.append(('canmeter.stx', 'Cursors.png', CANMETER_BOX))
    jobs.append(('placetile.stx', 'Cursors.png', PLACETILE_BOX))
    jobs.append(('energy.stx', 'Cursors.png', ENERGY_BOX))
    jobs.append(('tinydigits.stx', 'Cursors.png', TINYDIGITS_BOX))
    jobs.append(('cursor44.stx', 'Cursors.png', CURSOR44_BOX))
    jobs.append(('doors.stx', 'Cursors.png', (512, 144, 704, 192)))             # InteriorDoor, 3 doors x 4 frames
    jobs.append(('snow.stx', 'Cursors.png', (368, 192, 624, 208)))            # Game1.drawWeather, 16 frames
    jobs.append(('weatherdebris.stx', 'Cursors.png', (352, 1184, 528, 1232)))  # WeatherDebris: petals, leaves, fall; 11 frames
    jobs.append(('treeshadow.stx', 'Cursors.png', (663, 1011, 704, 1041)))      # Tree/Bush shadows
    jobs.append(('bushleaf.stx', 'Cursors.png', (355, 1200, 531, 1216)))        # Bush leaves, 11 frames
    jobs.append(('springonion.stx', 'Cursors.png', (0, 144, 48, 160)))          # Crop.draw forage crop 1, 3 variants
    jobs.append(('mailbubble.stx', 'Cursors.png', (0, 0, 35, 24)))              # built below: bubble + envelope
    jobs.append(('letterarrows.stx', 'Cursors.png', (352, 495, 377, 506)))      # LetterViewerMenu back / forward
    jobs.append(('mineclumps.stx', 'springobjects.png', (128, 496, 256, 528)))  # ResourceClump 752-758
    jobs.append(('greenclumps.stx', 'Objects_2.png', (64, 80, 128, 112)))       # ResourceClump 44, 46
    for name, src, box in (('grass', 'TerrainFeatures/grass', None), ('upperCavePlants', 'TerrainFeatures/upperCavePlants', None), ('bushes', 'TileSheets/bushes', None),
                           ('debris', 'TileSheets/debris', None), ('shadow', 'LooseSprites/shadow', None),
                           ('treeshadow_bare', 'LooseSprites/Cursors_1_6', (469, 298, 511, 329))):
        jobs.append((name + '.stx', f'art/{src}.png', box or (0, 0, *Image.open(stg / f'art/{src}.png').size)))
    for f in sorted((stg / 'art/TerrainFeatures').glob('*tree*.png')):              # Tree.cs sheets, one per type and season
        jobs.append((f.stem + '.stx', f'art/TerrainFeatures/{f.name}', (0, 0, *Image.open(f).size)))
    # letters 0-4, then their item boxes
    for i in range(5):
        jobs.append((f'letter{i}.stx', 'art/LooseSprites/letterBG.png', (i % 4 * 320, i // 4 * 204, i % 4 * 320 + 320, i // 4 * 204 + 180)))
    jobs.append(('letteritem.stx', 'art/LooseSprites/letterBG.png', (0, 180, 120, 204)))
    # SpriteText's Junimo letters, 32-255, 16 a row
    jobs.append(('junimofont.stx', 'art/LooseSprites/font_bold.png', (0, 224, 128, 448)))
    jobs.append(('SecretNotesImages.stx', 'art/TileSheets/SecretNotesImages.png', (0, 0, *Image.open(stg / 'art/TileSheets/SecretNotesImages.png').size)))
    jobs.append(('Mailbox.stx', 'art/Buildings/Mailbox.png', (0, 0, 16, 32)))
    jobs.append(('menubox.stx', 'MenuTiles.png', MENUBOX_BOX))
    # Game1.uncoloredMenuTexture, at a quarter
    jobs.append(('menuboxu.stx', 'art/Maps/MenuTilesUncolored.png', (0, 0, *Image.open(stg / 'art/Maps/MenuTilesUncolored.png').size)))
    jobs.append(('slot.stx', 'MenuTiles.png', SLOT_BOX))
    jobs.append(('slot_sel.stx', 'MenuTiles.png', SLOT_SEL_BOX))
    jobs.append(('rain.stx', 'art/TileSheets/rain.png', (0, 0, 64, 32)))
    written = []
    for name, src, box in jobs:
        im = picture(stg / src if '/' in src else stg / 'textures' / src)
        im = im.crop(box)
        if name in ('menubox.stx', 'menuboxu.stx'):
            im = im.resize((im.width // 4, im.height // 4), Image.NEAREST)
        if name == 'mailbubble.stx':
            c = Image.open(stg / 'textures/Cursors.png').convert('RGBA')
            im = Image.new('RGBA', (35, 24))
            im.paste(c.crop((141, 465, 161, 489)), (0, 0))
            im.paste(c.crop((189, 423, 204, 436)), (20, 0))
        if not im.getbbox():
            raise ValueError(f'{name}: {src} {box} is empty')
        b, note = encode(im)
        (out / name).write_bytes(b)
        print(f'{name}: {src} {box} -> {note}')
        written.append(out / name)
    written += animations(stg, out) + casino(stg, out)
    return written


# casino.c's sheet: where each Cursors piece (x, y, w, h) goes
CASINO = (((441, 424, 66, 13), (0, 0)), ((441, 385, 42, 13), (0, 13)), ((441, 398, 47, 13), (43, 13)), ((441, 411, 40, 13), (66, 0)),   # up to 10 wider in some languages
          ((415, 385, 26, 48), (0, 26)), ((306, 320, 16, 16), (26, 26)), ((384, 396, 15, 15), (42, 26)), ((399, 396, 15, 15), (57, 26)),
          ((211, 373, 9, 10), (72, 26)), ((403, 373, 9, 9), (81, 26)), ((375, 357, 3, 3), (90, 26)), ((379, 357, 3, 3), (93, 26)))


def casino(stg, out):
    """casino.stx: the slot machine's and Calico Jack's pieces of Cursors on one small sheet"""
    src = stg / 'textures/Cursors.png'
    c = Image.open(src).convert('RGBA')
    im = Image.new('RGBA', (106, 74))
    for (x, y, w, h), at in CASINO:
        piece = c.crop((x, y, x + w, y + h))
        if not piece.getbbox():
            raise ValueError(f'casino.stx: Cursors {(x, y, w, h)} is empty')
        im.paste(piece, at)
    (out / 'casino.stx').write_bytes(encode(im)[0])
    return [out / 'casino.stx']


def animations(stg, out):
    """TileSheets/animations is drawn at scale 1, i.e. 4x art (64 px frames): kept at a quarter, 10x52 frames of 16 px, split
    in 512 px pages. clumpanim.stx: rows 23 and 48 at the 128 px size ResourceClump draws (32 px frames, 4 and 5 of them)."""
    src = stg / 'art/TileSheets/animations.png'
    im = Image.open(src).convert('RGBA')
    with tempfile.TemporaryDirectory() as d:
        im.resize((im.width // 4, im.height // 4), Image.NEAREST).save(Path(d) / 'animations.png')
        written = list(pack_texture(Path(d) / 'animations.png', out, None))
    clump = Image.new('RGBA', (160, 64))
    for row, y, n in ((23, 0, 4), (48, 32, 5)):
        clump.paste(im.crop((0, row * 64, n * 128, row * 64 + 128)).resize((n * 32, 32), Image.NEAREST), (0, y))
    (out / 'clumpanim.stx').write_bytes(encode(clump)[0])
    bits = Image.new('RGBA', (32, 20))                                              # a felled stump's splinters, also drawn at scale 1
    bits.paste(im.crop((385, 1522, 512, 1601)).resize((32, 20), Image.NEAREST), (0, 0))
    (out / 'stumpbits.stx').write_bytes(encode(bits)[0])
    return written + [out / 'clumpanim.stx', out / 'stumpbits.stx']


if __name__ == '__main__':
    assert scythe_box(47) == (112, 80, 128, 96) and scythe_box(0) == (0, 0, 16, 16)
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    recut(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')
