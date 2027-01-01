"""Checks in a packaged converter that everything it needs is inside, and that it computes the same on each system. The app starts it with --selftest."""
import array, hashlib, importlib, io, math, runpy, sys
import xml.etree.ElementTree as ET
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
PARTS = 'unpack', 'pack', 'sfx', 'lame'
sys.path[:0] = [str(TOOLS / d) for d in PARTS]
names = [f.stem for d in PARTS for f in sorted((TOOLS / d).glob('*.py'))]
for n in names: importlib.import_module(n)
from PIL import Image
import fast, make_sfx, mp3, pack_texture


def same(what, data, digest):
    got = hashlib.md5(data).hexdigest()
    assert got == digest, f'{what}: {got}'


assert sys.flags.utf8_mode, 'not in UTF-8'
print('Texts in all languages: \u0131 \u0151 \u0416 \u984e \u9b5a \ud55c')          # an old Windows encoding has no place for these
b = io.BytesIO()
Image.new('RGBA', (8, 8), (1, 2, 3, 4)).save(b, 'png')
assert Image.open(io.BytesIO(b.getvalue())).getpixel((7, 7)) == (1, 2, 3, 4)
wave = array.array('h', (int(9000 * math.sin(i / 9)) for i in range(44100))).tobytes()
half = fast.rate(fast.mix(wave), 44103, 22050)
same('the filter', half, 'da55a3d2029301aaa939ae09328dfba4')
same('the ambience', fast.ima_blocks(half), '8f8a4ba0a8c33a42d9cec4d7fc4fa877')
same('the sounds', fast.ima_adpcm(wave), '08cf7412eeec11c0c2e44949a91ab4c4')
song = mp3.frames(b''.join(wave[i:i + 2] * 2 for i in range(0, len(wave), 2)))       # not its sum: LAME computes with fractions
assert len(song) >= 39 and sum(map(len, song[:39])) in range(16290, 16303), 'the songs'
same('MS ADPCM', fast.ms_adpcm(bytes(i * i % 251 for i in range(1400)), 140, 2), '06f9585ed2515b6df9e05b292ef9ed64')
assert fast.lzx(b'\0' * 40, 100) is None
page = Image.frombytes('RGBA', (96, 80), bytes(v for i in range(96 * 80) for v in (i % 256, i // 30, i * 7 % 256, 255 * (i % 13 > 2))))
same('the pictures', b''.join(pack_texture.encode(im)[0] for im in (page, page.crop((0, 0, 16, 9)))), 'd40d089dc5ea4282fbb6f69879b1dac9')
assert len(make_sfx.game_cues()) > 200, 'cues'
sys.path.insert(0, str(TOOLS / 'pcsave'))
import sample
farm = runpy.run_path(str(TOOLS / 'pcsave/convert.py'))                          # not by its name: that is the app's own convert.py
same('a farm', farm['convert'](ET.fromstring(sample.some()))[0], '31fd4a7cb08edc29e107bc0b14cd9ae5')
print(f'{len(names)} converters, Pillow and the libraries are complete')
