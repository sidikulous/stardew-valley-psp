"""The sheets only cutscenes draw from (src/game/events/event_sprites_*.c).
  textures/Cursors.png                     -> event_art.stx: the pieces of Cursors that lie across a 512 px page of it, together
                                              (0, 0) grandpaNight's sky, (0, 176) the same from x 159, mirrored on screen;
                                              (0, 352) balloonBirds; (160, 352) elliottBoat; (240, 352) sebastianFrogHouse; (300, 352) JoshMom
  art/Characters/KrobusRaven.png, art/LooseSprites/marnie_winter_dance.png -> as they are
  art/LooseSprites/Movies.png, Concessions.png, art/Maps/MovieTheaterScreen_TileSheet.png -> movie<i>.stx (512x128 a film), concessions.stx,
                                              moviebeam.stx: the same files pack_movies.py writes for the theater
"""
from pathlib import Path
from PIL import Image
from pack_texture import encode, pack_texture

CUTS = [((0, 1453, 480, 176), (0, 0)), ((159, 1453, 480, 176), (0, 176)), ((388, 1894, 144, 22), (0, 352)),
        ((461, 1843, 64, 51), (160, 352)), ((641, 1534, 48, 37), (240, 352)), ((416, 1931, 116, 65), (300, 352))]   # x, y, w, h -> at
WHOLE = ['Characters/KrobusRaven', 'LooseSprites/marnie_winter_dance']
FILMS = 8


def pack(stg, out):
    stg, out, written = Path(stg), Path(out), []
    cur, im = Image.open(stg / 'textures/Cursors.png').convert('RGBA'), Image.new('RGBA', (512, 417))
    for (x, y, w, h), at in CUTS:
        piece = cur.crop((x, y, x + w, y + h))
        assert piece.getbbox(), (x, y)
        im.paste(piece, at)
    (out / 'event_art.stx').write_bytes(encode(im)[0])
    written.append(out / 'event_art.stx')
    for s in WHOLE:
        written += pack_texture(stg / f'art/{s}.png', out, None)
    parts = [(f'movie{i}', 'LooseSprites/Movies', (0, i * 128, 512, i * 128 + 128)) for i in range(FILMS)]
    parts += [('concessions', 'LooseSprites/Concessions', (0, 0, 128, 48)), ('moviebeam', 'Maps/MovieTheaterScreen_TileSheet', (224, 0, 320, 112))]
    for name, s, box in parts:
        p = stg / f'art/{s}.png'
        (out / f'{name}.stx').write_bytes(encode(Image.open(p).convert('RGBA').crop(box))[0])
        written.append(out / f'{name}.stx')
    return written
