"""Reads the .xnb files of Stardew Valley 1.6.15 (XNA content files) and the tIDE maps inside some of them.

  load(path)        a dict, list or string of the data; Texture, Font or bytes (a map) for the other kinds
  read_map(bytes)   a tBIN map

Data classes come from gamedata.txt: one line for each class of StardewValley.GameData, its fields in the order of the file.
'<Base' puts the fields of another class in front. After the colon: i integer or enum, b boolean, f float, d double, v Vector2, p Point,
r Rectangle, c Color; '?' in front: may be null. A field without a letter is a reference: the file tells its type.
Each file must be read to its last byte. A file with a different structure is therefore an error, not a wrong value."""
import json, struct
from pathlib import Path
from PIL import Image
from fast import lzx, plain_colours

CLASSES = {}
for line in Path(__file__).with_name('gamedata.txt').read_text(encoding='utf-8').splitlines():
    head, *fields = line.split()
    name, _, base = head.partition('<')
    CLASSES[name] = base, [tuple((f + ':').split(':')[:2]) for f in fields]


def fields_of(name):
    base, own = CLASSES[name]
    return (fields_of(base) if base else []) + own


def number(v):                       # 1.0 is written as 1
    return int(v) if v == int(v) else v


VALUES = {'System.Int32': 'i', 'System.Boolean': 'b', 'System.Single': 'f', 'System.Double': 'd', 'System.Char': 'h', 'Microsoft.Xna.Framework.Vector2': 'v',
          'Microsoft.Xna.Framework.Vector3': 'w', 'Microsoft.Xna.Framework.Point': 'p', 'Microsoft.Xna.Framework.Rectangle': 'r', 'Microsoft.Xna.Framework.Color': 'c'}


class Texture:
    def __init__(self, w, h, data):
        self.w, self.h, self.data = w, h, data

    def image(self):
        return Image.frombytes('RGBA', (self.w, self.h), self.data)


class Font:
    """glyphs: {character: (x, y, w, h in the texture, x and y from the pen, the three parts of its width)}"""
    def __init__(self, texture, rects, crops, chars, line, spacing, kerning, default):
        if not len(rects) == len(crops) == len(chars) == len(kerning):
            raise ValueError('the tables of the font have different lengths')
        self.texture, self.line, self.spacing, self.default = texture, line, spacing, default
        self.glyphs = {ord(c): (r['x'], r['y'], r['width'], r['height'], o['x'], o['y'], k['x'], k['y'], k['z']) for c, r, o, k in zip(chars, rects, crops, kerning)}


class Reader:
    def __init__(self, data):
        self.b, self.p = data, 0
        names = []
        for _ in range(self.varint()):
            names.append(self.string())
            self.p += 4                                          # the reader's version
        self.enums = {generic(n)[1][0] for n in names if generic(n)[0].endswith('.EnumReader')}
        self.types = [self.reader(*generic(n)) for n in names]
        if self.varint():
            raise ValueError('shared resources are not supported')

    def take(self, fmt, size):
        v = struct.unpack_from(fmt, self.b, self.p)
        self.p += size
        return v

    def varint(self):
        v = shift = 0
        while True:
            c = self.b[self.p]
            self.p += 1
            v |= (c & 127) << shift
            if c < 128: return v
            shift += 7

    def string(self):
        n = self.varint()
        self.p += n
        return self.b[self.p - n:self.p].decode('utf-8')

    def value(self, kind):
        if kind[0] == '?':
            return self.value(kind[1:]) if self.take('<B', 1)[0] else None
        if kind == 'i': return self.take('<i', 4)[0]
        if kind == 'b': return self.take('<B', 1)[0] != 0
        if kind == 'f': return number(self.take('<f', 4)[0])
        if kind == 'd': return number(self.take('<d', 8)[0])
        if kind == 'v': return dict(zip('xy', map(number, self.take('<2f', 8))))
        if kind == 'w': return dict(zip('xyz', map(number, self.take('<3f', 12))))
        if kind == 'p': return dict(zip('xy', self.take('<2i', 8)))
        if kind == 'r': return dict(zip(('x', 'y', 'width', 'height'), self.take('<4i', 16)))
        if kind == 'c': return dict(zip('rgba', self.take('<4B', 4)))
        if kind == 'h':
            c = self.b[self.p]
            n = 1 if c < 0x80 else 2 if c < 0xE0 else 3 if c < 0xF0 else 4
            self.p += n
            return self.b[self.p - n:self.p].decode('utf-8')
        raise ValueError(kind)

    def object(self):
        i = self.varint()
        return self.types[i - 1]() if i else None

    def item(self, type_name):
        """how to read an element of a list or dictionary: values stand there directly, references with their type in front"""
        name, args = generic(type_name)
        kind = 'i' if type_name in self.enums else VALUES.get(name)
        if name == 'System.Nullable':
            kind = '?' + ('i' if args[0] in self.enums else VALUES[args[0]])
        return (lambda: self.value(kind)) if kind else self.object

    def reader(self, name, args):
        short = name.rsplit('.', 1)[-1]
        if short in ('ListReader', 'ArrayReader'):
            one = self.item(args[0])
            return lambda: [one() for _ in range(self.take('<I', 4)[0])]
        if short == 'DictionaryReader':
            key, one = self.item(args[0]), self.item(args[1])
            return lambda: {key(): one() for _ in range(self.take('<I', 4)[0])}      # in the order of the file: it matters to the game
        if short == 'ReflectiveReader':
            if args[0] == 'System.Object': return self.object
            fields = fields_of(args[0].removeprefix('StardewValley.GameData.'))
            return lambda: {n: self.value(k) if k else self.object() for n, k in fields}
        if short == 'StringReader': return self.string
        if short == 'Texture2DReader': return self.texture
        if short == 'SpriteFontReader':
            return lambda: Font(self.object(), self.object(), self.object(), self.object(), self.value('i'), self.value('f'), self.object(), self.value('?h'))
        if name in ('xTile.Pipeline.TideReader', 'BmFont.XmlSourceReader'):
            return self.blob if short == 'TideReader' else self.string
        kind = VALUES.get('System.' + short.removesuffix('Reader')) or VALUES.get('Microsoft.Xna.Framework.' + short.removesuffix('Reader')) or ('i' if short == 'EnumReader' else None)
        if kind: return lambda: self.value(kind)

        def unknown(): raise ValueError('no reader for ' + name)
        return unknown

    def blob(self):
        n, = self.take('<i', 4)
        self.p += n
        return self.b[self.p - n:self.p]

    def texture(self):
        form, w, h, mips, size = self.take('<i4I', 20)
        data = self.b[self.p:self.p + size]
        self.p += size
        if mips != 1: raise ValueError('a texture with %d sizes' % mips)
        if form in (4, 5, 6):
            data = Image.frombytes('RGBA', (w, h), data, 'bcn', form - 3).tobytes()
        elif form: raise ValueError('texture format %d' % form)
        if len(data) != w * h * 4: raise ValueError('%d bytes for a texture of %d x %d' % (len(data), w, h))
        return Texture(w, h, plain_colours(data))


def generic(name):
    """'A`2[[B, assembly],[C`1[[D]]]]' -> ('A', ['B', 'C`1[[D]]'])"""
    head, bracket, rest = name.partition('[[')
    head = head.split(',')[0].split('`')[0].strip()
    if not bracket: return head, []
    args, deep, start = [], 0, 0
    rest = '[' + rest
    for i, c in enumerate(rest):
        if c == '[':
            deep += 1
            if deep == 1: start = i + 1
        elif c == ']':
            deep -= 1
            if deep == 0: args.append(bare(rest[start:i]))
            if deep < 0: break
    return head, args


def bare(name):
    """without the assembly's name at the end"""
    deep = 0
    for i, c in enumerate(name):
        deep += (c == '[') - (c == ']')
        if c == ',' and not deep: return name[:i].strip()
    return name.strip()


def load(path):
    b = Path(path).read_bytes()
    if b[:3] != b'XNB' or b[4] != 5 or struct.unpack_from('<I', b, 6)[0] != len(b):
        raise ValueError(f'{path}: not a complete .xnb file')
    data = b[10:]
    if b[5] & 0x80:
        data = lzx(b[14:], struct.unpack_from('<I', b, 10)[0])
        if data is None: raise ValueError(f'{path}: damaged')
    elif b[5] & 0x40: raise ValueError(f'{path}: LZ4 is not supported')
    r = Reader(data)
    try:
        v = r.object()
    except (ValueError, KeyError, IndexError, struct.error) as e:
        raise ValueError(f'{path}: {e}') from e
    if r.p != len(data): raise ValueError(f'{path}: read {r.p} of {len(data)} bytes')
    return v


def read_map(b):
    """tBIN10, the binary map format of tIDE: {props, sheets: [...], layers: [{..., tiles: [{x, y, sheet, index, props, anim}]}]}"""
    p = 6
    if b[:6] != b'tBIN10': raise ValueError('not a tBIN10 map')

    def u8():
        nonlocal p
        p += 1
        return b[p - 1]

    def i32():
        nonlocal p
        p += 4
        return struct.unpack_from('<i', b, p - 4)[0]

    def text():
        nonlocal p
        n = i32()
        p += n
        return b[p - n:p].decode('utf-8')

    def f32():
        nonlocal p
        p += 4
        return number(struct.unpack_from('<f', b, p - 4)[0])

    def size(): return i32(), i32()

    def props(): return {text(): (lambda: u8() != 0, i32, f32, text)[u8()]() for _ in range(i32())}
    m = {'id': text(), 'desc': text(), 'props': props(), 'sheets': [], 'layers': []}
    for _ in range(i32()):
        m['sheets'].append({'id': text(), 'desc': text(), 'image': text(), 'sheet': size(), 'tile': size(), 'margin': size(), 'spacing': size(), 'props': props()})
    for _ in range(i32()):
        la = {'id': text(), 'visible': u8() != 0, 'desc': text(), 'size': size(), 'tile': size(), 'props': props(), 'tiles': []}
        sheet = None

        def still():
            t = {'sheet': sheet, 'index': i32()}
            u8()                                                  # the blend mode
            t['props'] = props()
            return t
        for y in range(la['size'][1]):
            x = 0
            while x < la['size'][0]:
                c = u8()
                if c == 0x54: sheet = text()                      # T
                elif c == 0x4E: x += i32()                        # N: empty tiles
                elif c == 0x53:                                   # S
                    la['tiles'].append({'x': x, 'y': y, **still()})
                    x += 1
                elif c == 0x41:                                   # A
                    interval, left, frames = i32(), i32(), []
                    while left:
                        c = u8()
                        if c == 0x54: sheet = text()
                        elif c == 0x53:
                            frames.append(still())
                            left -= 1
                        else: raise ValueError('map: a bad frame')
                    la['tiles'].append({'x': x, 'y': y, 'sheet': frames[0]['sheet'], 'index': frames[0]['index'], 'props': props(),
                                        'anim': (interval, [(f['sheet'], f['index']) for f in frames])})
                    x += 1
                else: raise ValueError(f'map: tile code {c} at {p}')
        m['layers'].append(la)
    if p != len(b): raise ValueError(f'map: {len(b) - p} bytes more than expected')
    return m


def write_json(path, value, indent=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=indent, separators=None if indent else (',', ':')), encoding='utf-8')
