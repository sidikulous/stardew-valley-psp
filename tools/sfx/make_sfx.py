#!/usr/bin/env python3
"""Extract the game's SFX cues from the user's own XACT banks into assets/sfx.bin.

  python3 tools/sfx/make_sfx.py CONTENT/XACT STAGING sfx.bin
  python3 tools/sfx/make_sfx.py --cues            prints the sounds that the game code plays (cues.txt of the converter app)

sfx.bin: "SFX5", u16le rows, u16 curves, then
  rows { char name[24]; u32 samples, offset; s16 cents (the sound's own), cents_lo, cents_hi (random, added to it);
         u16 gain_lo, gain_hi (4096 = 1); u8 loops, category (0 sound, 1 music, 2 ambient, 3 footsteps), reverb,
         flags (1 = stereo, 2 = a simple sound: a pitch asked for at the start counts even without a curve for it),
         limit (that many of the cue at once, 0 = any), what then (0 the new one doesn't play, else the oldest stops),
         filter (0 none, 1 low, 2 band, 3 high pass), pad; u16 filter Hz lo, hi, Q x 100 lo, hi; s8 curve[4] (-1 none); u16 pad }   64 bytes
  curves { u8 variable (0 Volume, 1 Frequency, 2 Charge, 3 Pitch), parameter (0 volume in 1/100 dB, 1 cents, 3 filter Hz,
         4 filter Q), points, pad; 16 x { f32 at, value } }                                                                 132 bytes
then each sound's IMA ADPCM (44100 Hz: the middle (L + R) / 2, then for a stereo sound as many bytes of the side (L - R) / 2, 4 bits a sample,
low nibble first, starting from 0). Variants of one cue follow each other, each as likely as the others. Afterwards every sound literal in src/game must resolve to a packed cue, else exit 1."""
import glob, json, os, re, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'unpack')]
import xact
from fast import ima_adpcm, peak, rate
from make_tracks import curves_of, sound_extra, sound_offsets
from xact import u8, u16, u32

RATE = 44100   # PSP sceAudio hardware channels are fixed at 44.1 kHz
# our cue -> Stardew cue (from the decompiled game's playSound calls)
CUES = {
    'hoe': 'hoeHit', 'water': 'wateringCan', 'refill': 'slosh', 'cut': 'cut',
    'chop': 'axchop', 'break': 'stoneCrack', 'plant': 'dirtyHit', 'harvest': 'harvest',
    'ship': 'Ship', 'fail': 'cancel', 'shwip': 'shwip',
}
SRC = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'src/game')

def calls(text, name):   # what stands between the parentheses of each call
    for m in re.finditer(name, text):
        i, deep = m.end(), 1
        while deep and i < len(text):
            deep += {'(': 1, ')': -1}.get(text[i], 0)
            i += 1
        yield text[m.end():i - 1]

def without_tests(text):   # a source file as the game sees it: its host tests' #ifdef SDWV_..TEST parts out, their #else parts in
    out, skip, stack = [], 0, []
    for line in text.split('\n'):
        m = re.match(r'\s*#\s*(if|ifdef|ifndef|else|elif|endif)\b\s*(\w*)', line)
        if m and m[1] in ('if', 'ifdef', 'ifndef'):
            stack.append(bool(re.fullmatch(r'ifdef SDWV_\w*TEST', m[1] + ' ' + m[2])))
            skip += stack[-1]
        elif m and m[1] == 'else' and stack[-1]: stack[-1] = False; skip -= 1
        elif m and m[1] == 'endif': skip -= stack.pop()
        elif not skip: out.append(line)
    return '\n'.join(out)

def game_cues():   # literals in eng_play_sound(...) calls, plus SFX("cue") markers for names passed through variables
    if not os.path.isdir(SRC):                    # the converter app has the list instead of the sources
        return set(open(os.path.join(HERE, 'cues.txt'), encoding='utf-8').read().split())
    out = set()
    for f in glob.glob(os.path.join(SRC, '*/*.c')):
        if f.endswith('_test.c'): continue
        text = without_tests(open(f, encoding='utf-8').read())
        for call in calls(text, r'\b(?:eng_play_sound(?:_pitch)?|mon_sound|proj_basic|eng_sound_start|\w*sound_after|\w*sound_later)\((?!const )'):
            out.update(re.findall(r'"([^"]+)"', re.sub(r'(?:strcmp|obj_id)\([^)]*\)', '', call)))
        out.update(re.findall(r'(?:->|\.)(?:cue|end_cue)\s*=\s*"([^"]+)"', text))
        out.update(re.findall(r'\bSFX\("([^"]+)"\)', text))
        out.update(re.findall(r'(?:/|")playSound (\w+)', text))       # the scenes the code itself writes
    return out

def script_cues(staging):   # what the event and festival scripts play by name (playSound, stopSound, playPetSound), from the unpacked data
    out = set()
    for f in [*glob.glob(os.path.join(staging, 'data/Data/Events/*.json')), *glob.glob(os.path.join(staging, 'data/Data/Festivals/*.json'))]:
        out.update(re.findall(r'(?:playSound|playPetSound)\s+([A-Za-z0-9_]+)', open(f, encoding='utf-8').read()))
    for f in glob.glob(os.path.join(staging, 'data/Data/Movies*.json')):   # the films: their scenes' Sound, and scripts
        out.update(re.findall(r'(?:playSound\s+|"Sound":\s*")([A-Za-z0-9_]+)', open(f, encoding='utf-8').read()))
    return out

def data_cues(staging):   # what the data names: the voices of farm animals and pets, machines at work, and whatever else is called a sound
    out = set()
    def walk(o, key):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, k if k != 'Id' or 'sound' not in key.lower() else key)     # Machines: "Sounds": [ { "Id": ... } ]
        elif isinstance(o, list):
            for v in o:
                walk(v, key)
        elif isinstance(o, str) and re.search('sound|cue$', key, re.I) and re.fullmatch(r'[A-Za-z0-9_]+', o):
            out.add(o)
    for f in glob.glob(os.path.join(staging, 'data/Data/*.json')):
        walk(json.load(open(f, encoding='utf-8')), '')
    return out

VARS = ['Volume', 'Frequency', 'Charge', 'Pitch']      # engine.h CUE_*

def cue_limits(b):
    """{cue: (instances at once, 0 = the new one fails, else the oldest stops)} for the cues that have a limit (Cue.Play)"""
    nsimple, ncomplex, comp, names, out = u16(b, 0x13), u16(b, 0x15), u32(b, 0x26), u32(b, 0x42), {}
    for i in range(ncomplex):
        o = comp + 15 * i
        if 0 < u8(b, o + 9) < 255: out[xact._cstr(b, u32(b, names + 6 * (nsimple + i)))] = (u8(b, o + 9), u8(b, o + 14) >> 3)
    return out

def filter_range(b, off):
    """(Hz lo, hi, Q x 100 lo, hi) of a sound's filter: PlayWaveEvent rolls it when the event has a range"""
    if not u8(b, off) & 1: return 0, 0, 0, 0
    p = xact.clip_at(b, off)
    e, how = u32(b, p + 1) + 1, u16(b, p + 5)
    if not how & 1: return 0, 0, 0, 0
    if u32(b, e) & 31 == 4 and u16(b, e + 6 + 10 + 22) & 0x4000:
        r = struct.unpack_from('<4f', b, e + 6 + 10 + 6)
        return round(r[0]), round(r[1]), round(r[2] * 100), round(r[3] * 100)
    return (u16(b, p + 7),) * 2 + (how >> 3,) * 2

def main(xact_dir, staging, out_path):
    xsb = os.path.join(xact_dir, 'Sound Bank.xsb')
    banks, cues = xact.read_xsb(xsb)[0], xact.read_variants(xsb)
    b = open(xsb, 'rb').read()
    offsets = sound_offsets(b)
    reverb = {c: any(b[o] & 0x10 for o in v) for c, v in offsets.items()}   # the same for every variant of a cue
    waves = {i: xact.read_xwb(os.path.join(xact_dir, n + '.xwb')) for i, n in enumerate(banks)}
    want = dict(CUES)
    song = lambda c: cues.get(c) and all(v[7] == 2 for v in cues[c])   # category Music: make_tracks.py's, eng_play_sound streams it
    want.update((c, c) for c in sorted(game_cues()) if c not in want and not song(c))   # any other name is the game's own cue
    want.update((c, c) for c in sorted(script_cues(staging) | data_cues(staging)) if c not in want and cues.get(c) and not song(c))   # a script may name one the bank doesn't have
    missing = sorted(o for o, c in want.items() if not cues.get(c))
    if missing:
        sys.exit('no such cue in the sound bank: %s' % missing)
    curves, used, limits = curves_of(os.path.join(xact_dir, 'FarmerSounds.xgs')), [], cue_limits(b)
    done, rows, data = {}, [], []
    for ours, theirs in want.items():
        assert len(ours) < 24, ours
        for o in offsets[theirs]:
            (bank, track, lo, hi, glo, ghi, _, cat), = xact._sound_info(b, o)      # no clip of the game picks among waves
            loops, mode, _, _, cv = sound_extra(b, o)
            own = xact._s16(b, o + 4)
            assert loops in (0, 255), ours
            for c in cv:
                assert curves[c][0] in VARS and curves[c][1] in (0, 1, 3, 4) and len(curves[c][2]) <= 16, ours
                if c not in used: used.append(c)
            if (bank, track) not in done:
                entry = waves[bank][track]
                pcm, side = (rate(xact.channel(entry, s), entry[2], RATE) for s in (False, True))
                two = entry[1] == 2 and peak(side) > 2                     # else both sides are the same
                assert pcm, ours
                done[bank, track] = (len(pcm) // 2, sum(map(len, data)), two)
                data.append(ima_adpcm(pcm) + (ima_adpcm(side) if two else b''))
            n, off, two = done[bank, track]
            rows.append((ours.encode(), n, off, own, lo - own, hi - own, round(glo * 4096), round(ghi * 4096), loops, {2: 1, 4: 2, 5: 3}.get(cat, 0), reverb[theirs],
                         two | (not u8(b, o) & 1) << 1, *limits.get(theirs, (0, 0)), mode, 0, *filter_range(b, o), *([used.index(c) for c in cv] + [-1] * 4)[:4], 0))
    base, blob = 8 + 64 * len(rows) + 132 * len(used), bytearray(b'SFX5' + struct.pack('<2H', len(rows), len(used)))
    for r in rows:
        blob += struct.pack('<24sII3h2H8B4H4bH', *r[:2], base + r[2], *r[3:])
    for c in used:
        var, par, pts = curves[c]
        blob += struct.pack('<4B', VARS.index(var), par, len(pts), 0) + b''.join(struct.pack('<2f', *p) for p in pts).ljust(128, b'\0')
    assert len(blob) == base
    open(out_path, 'wb').write(bytes(blob) + b''.join(data))
    print('OK: %s: %d cues, %d sounds, %d KB' % (out_path, len(want), len(done), (base + sum(map(len, data))) // 1024))

if __name__ == '__main__':
    if sys.argv[1:] == ['--cues']: print('\n'.join(sorted(game_cues())))
    elif len(sys.argv) != 4: sys.exit(__doc__)
    else: main(*sys.argv[1:])
