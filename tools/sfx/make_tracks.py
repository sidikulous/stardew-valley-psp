#!/usr/bin/env python3
"""Music and ambient cues from the user's own XACT banks -> assets/music/ for the streams in src/engine/audio.c.

  python3 tools/sfx/make_tracks.py CONTENT/XACT STAGING assets/music [K/N]     K/N: only part K of N of the waves; part 0 also writes the tables

tracks.bin: "TRK1", u16le cues, u16 curves, then
  cue rows   { char name[32]; u16 wave; u16 loops (0 once, 255 for ever, else that many repeats); u16 gain (4096 = 1);
               u8 category (engine.h VOL_*, + 128 reverb), filter (0 none, 1 low, 2 band, 3 high pass); u16 filter Hz, filter Q x 100;
               s8 curve[4] (-1 none) }                      48 bytes; variants of one cue follow each other
  curve rows { u8 variable (0 Volume, 1 Frequency), parameter (0 volume in 1/100 dB, 3 filter Hz, 4 filter Q), points, pad;
               16 x { f32 at, value } }                     132 bytes (XACT RPC curves)
<wave>.mp3: songs. 1024 bytes { "SMP3", u32le samples, rate, slot bytes, channels }, then the MP3 frames of 128 kbit/s stereo, each in a slot of
  418 bytes. The first two frames hold what comes before the song: a decoder starts there, and its output is thrown away.
<wave>.adp: ambience and filtered cues. 1024 bytes { "SADP", u32le samples, rate, block bytes, channels }, then IMA ADPCM blocks of 1024 bytes; stereo
  waves have a block of the middle (L + R) / 2, then one of the side (L - R) / 2, in turn. A block: s16 first sample, u8 step index, pad, 2040
  codes low nibble first (= WAV's IMA ADPCM; tools/unpack/sound.c).
  Bit 11 of the wave's number tells the two apart.
Every cue of the bank's Music and Ambient categories is packed, plus the crickets of AmbientLocationSounds and whatever
else the staged data asks for as music.
A looping sound loops as a whole (no wave in the bank has an inner loop region); it is encoded with its own end in front,
so that the first block starts in the state the last one leaves. Rain and surf are mostly treble, which MP3 keeps badly, and the
filter needs the main processor anyway: so only the songs are MP3, which the PSP's Media Engine decodes."""
import array, glob, json, os, re, struct, sys
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lame')]
import xact
import fast
import mp3
from xact import u8, u16, u32

BLOCK, PER = 1024, 2041          # bytes, samples of one block
RATE = 44100
LEAD = 2                         # frames before a song
VARS = {'Volume': 0, 'Frequency': 1}
CATS = {2: 1, 4: 2, 5: 3}        # settings file order -> VOL_*


def wave_table(path):
    """[(samples, loop start, loop length)] of a wave bank (read_xwb leaves these out)"""
    with open(path, 'rb') as f:
        h = f.read(0x34)
        seg = [struct.unpack_from('<II', h, 12 + 8 * i) for i in range(2)]
        f.seek(seg[0][0]); bd = f.read(seg[0][1])
        n, esz = u32(bd, 4), u32(bd, 0x48)
        f.seek(seg[1][0]); m = f.read(n * esz)
    return [(u32(m, i * esz) >> 4, u32(m, i * esz + 16), u32(m, i * esz + 20)) for i in range(n)]


def curves_of(xgs):
    """{offset in the settings file: (variable name, parameter, [(at, value)])}"""
    g = open(xgs, 'rb').read()
    nvar, ncurve, off, names = u16(g, 21), u16(g, 27), u32(g, 0x41), u32(g, 0x3D)
    names = [n.decode() for n in g[names:].split(b'\0')[:nvar]]
    out = {}
    for _ in range(ncurve):
        n = u8(g, off + 2)
        out[off] = (names[u16(g, off)], u16(g, off + 3), [struct.unpack_from('<ff', g, off + 5 + 9 * i) for i in range(n)])
        off += 5 + 9 * n
    return out


def sound_extra(b, off):
    """(loops, filter mode + 1 or 0, filter Hz, filter Q x 100, [curve offsets]) of one sound: what read_variants doesn't tell"""
    flags, curves = u8(b, off), []
    p = off + (10 if flags & 1 else 12)      # after the number of clips, or the wave
    if flags & 0x0E:
        q, end = p + 2, p + u16(b, p)
        while q < end:
            n = u8(b, q); curves += [u32(b, q + 1 + 4 * k) for k in range(n)]; q += 1 + 4 * n
    if not flags & 1:
        return 0, 0, 0, 0, curves
    p = xact.clip_at(b, off)
    clip, how, hz = u32(b, p + 1), u16(b, p + 5), u16(b, p + 7)
    eid = u32(b, clip + 1) & 31
    loops = u8(b, clip + 7 + (5 if eid in (1, 4) else 2))
    return (loops,) + ((how >> 1 & 3) + 1, hz, how >> 3) + (curves,) if how & 1 else (loops, 0, 0, 0, curves)


def sound_offsets(b):
    """{cue: [offsets of its sounds]}; variants that name a wave directly have none"""
    nsimple, ncomplex, ncues = u16(b, 0x13), u16(b, 0x15), u16(b, 0x19)
    simple, comp, names = u32(b, 0x22), u32(b, 0x26), u32(b, 0x42)
    names = [xact._cstr(b, u32(b, names + 6 * i)) for i in range(ncues)]
    out = {names[i]: [u32(b, simple + 5 * i + 1)] for i in range(nsimple)}
    for i in range(ncomplex):
        o = comp + 15 * i
        if u8(b, o) & 4: out[names[nsimple + i]] = [u32(b, o + 1)]; continue
        vt = u32(b, o + 1); n, kind = u16(b, vt), u16(b, vt + 2) >> 3 & 7
        size = {0: 5, 1: 6, 3: 16, 4: 5}[kind]
        out[names[nsimple + i]] = [u32(b, vt + 8 + size * k) for k in range(n)] if kind else []
    return out


def asked(staging):
    """names the data asks for as music: Data/Locations, LocationContexts, map Music properties, events, festivals"""
    out, data = set(), os.path.join(staging, 'data/Data')
    load = lambda n: json.load(open(os.path.join(data, n), encoding='utf-8'))
    if load('AudioChanges.json'):
        sys.exit('Data/AudioChanges has entries: make_tracks.py only reads the banks')
    for d in list(load('Locations.json').values()) + list(load('LocationContexts.json').values()):
        out.update(m['Track'] for m in d.get('Music') or [])
        out.update(d.get(k) for k in ('MusicDefault', 'DefaultMusic', 'DayAmbience', 'NightAmbience'))
    for f in glob.glob(os.path.join(data, 'Events/*.json')) + glob.glob(os.path.join(data, 'Festivals/*.json')):
        if '.' in os.path.basename(f)[:-5]: continue               # a translation
        for k, v in json.load(open(f, encoding='utf-8')).items():
            if not isinstance(v, str): continue
            cmds = v.split('/')
            if len(cmds) > 3 and re.fullmatch(r'follow|-?\d+ -?\d+', cmds[1]): out.add(cmds[0])
            out.update(m for m in re.findall(r'(?:^|/)playMusic ([^/\s]+)', v) if m != 'samBand')
    for f in glob.glob(os.path.join(staging, 'maps/*.json')):
        p = json.load(open(f, encoding='utf-8'))
        p = p.get('mapProps') or p.get('properties') or {}
        if isinstance(p, dict) and p.get('Music'): out.add(p['Music'].split(' ')[-1])
    return {c for c in out if c and c not in ('none', 'continue', 'silence') and 'pause' not in c}


def places(out, staging):
    """places.txt: what Data/Locations and LocationContexts say about music, one tab-separated line each ('-' = null):
    L name, MusicDefault, MusicContext, flags 1 ignored in rain, 2/4/8/16 in spring/summer/fall/winter, 32 in fall debris, 64 town theme
    C name, DefaultMusic, its condition, flags 1 DefaultMusicDelayOneScreen 2 PlayRandomAmbientSounds, DayAmbience, NightAmbience
    M track, condition: the Music list of the line above"""
    load = lambda n: json.load(open(os.path.join(staging, 'data/Data', n), encoding='utf-8'))
    rows, ctx = [], ['Default', 'SubLocation', 'MusicPlayer', 'Event', 'MiniGame', 'ImportantSplitScreenMusic']
    bits = ['MusicIgnoredInRain', 'MusicIgnoredInSpring', 'MusicIgnoredInSummer', 'MusicIgnoredInFall', 'MusicIgnoredInWinter',
            'MusicIgnoredInFallDebris', 'MusicIsTownTheme']
    flags = lambda d, names: sum(1 << i for i, n in enumerate(names) if d.get(n))
    music = lambda d: [('M', m['Track'], m.get('Condition') or '-') for m in d.get('Music') or []]
    for k, d in load('Locations.json').items():
        if not d.get('Music') and not d.get('MusicDefault'): continue
        c = d.get('MusicContext') or 0
        rows += [('L', k, d.get('MusicDefault') or '-', ctx.index(c) if isinstance(c, str) else c, flags(d, bits))] + music(d)
    for k, d in load('LocationContexts.json').items():
        rows += [('C', k, d.get('DefaultMusic') or '-', d.get('DefaultMusicCondition') or '-',
                  flags(d, ['DefaultMusicDelayOneScreen', 'PlayRandomAmbientSounds']), d.get('DayAmbience') or '-', d.get('NightAmbience') or '-')] + music(d)
    with open(os.path.join(out, 'places.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.writelines('\t'.join(map(str, r)) + '\n' for r in rows)


def jukebox(out, staging):
    """jukebox.txt: Data/JukeboxTracks in its order, tab-separated: key, Available (- null, 0, 1), Name, AlternativeTrackIds..."""
    d = json.load(open(os.path.join(staging, 'data/Data/JukeboxTracks.json'), encoding='utf-8'))
    with open(os.path.join(out, 'jukebox.txt'), 'w', encoding='utf-8', newline='\n') as f:
        for k, t in d.items():
            f.write('\t'.join([k, '-' if t.get('Available') is None else str(int(t['Available'])), t['Name']] + (t.get('AlternativeTrackIds') or [])) + '\n')


def song(entry, n, loop):
    """(samples, channels, slots) of one wave"""
    src, pcm = entry[2], xact.samples(entry)
    if entry[1] == 2: one = [array.array('h', pcm)[c::2][:n].tobytes() for c in (0, 1)]
    else: one = [pcm[:2 * n]] * 2
    silent = entry[1] == 1 or fast.peak(fast.mix(pcm, True)) <= 2
    lead = LEAD * mp3.PER - mp3.DELAY
    n, pad = len(one[0]) // 2, 2 * src // 10 if loop else 0         # a fifth of a second of its own on both sides
    total, both = round(n * RATE / src), []
    for pcm in one:
        if loop:
            ring = pcm * (pad // n + 1)
            pcm = ring[len(ring) - 2 * pad:] + pcm + ring[:2 * pad]
        pcm, at = fast.rate(pcm, src, RATE), round(pad * RATE / src) - lead
        both.append(array.array('h', pcm[2 * at:] if loop else bytes(2 * lead) + pcm))
    pcm = array.array('h', bytes(4 * len(both[0])))
    pcm[::2], pcm[1::2] = both
    need = LEAD - -total // mp3.PER
    pcm = pcm.tobytes().ljust(4 * (need + 1) * mp3.PER, b'\0')
    slots = mp3.frames(pcm)[:need]
    assert len(slots) == need
    return total, 1 if silent else 2, b''.join(f.ljust(mp3.SLOT, b'\0') for f in slots)


def encode(entry, n, loop):
    """(samples, channels, blocks) of one wave"""
    total, mid = signal(entry, n, loop, RATE, False)
    side = signal(entry, n, loop, RATE, True) if entry[1] == 2 else None
    if not side: return total, 1, mid
    return total, 2, b''.join(mid[i:i + BLOCK] + side[1][i:i + BLOCK] for i in range(0, len(mid), BLOCK))


def signal(entry, n, loop, rate, side):
    """(samples, blocks) of the middle or the side; None = the side is silent: a mono wave"""
    src, pcm = entry[2], xact.channel(entry, side)[:2 * n]                 # 2 bytes a sample
    if side and fast.peak(pcm) <= 2: return None
    n, lead, pad = len(pcm) // 2, 0, 0
    if loop:                                 # the sound's end before its start and its start after its end
        pad = (PER + 64) * src // rate + 1
        ring = pcm * (pad // n + 1)
        pcm = ring[len(ring) - 2 * pad:] + pcm + ring[:512]
        lead = PER
    pcm = fast.rate(pcm, src, rate)
    total, at = round(n * rate / src), round(pad * rate / src) - lead
    body = fast.ima_blocks(pcm[2 * at:2 * (at + lead + total)].ljust(2 * (lead + total), b'\0'))
    return total, body[BLOCK if lead else 0:]


def main(xact_dir, staging, out, part=0, parts=1):
    xsb = os.path.join(xact_dir, 'Sound Bank.xsb')
    b = open(xsb, 'rb').read()
    banks, cues, sounds = xact.read_xsb(xsb)[0], xact.read_variants(xsb), sound_offsets(b)
    waves = [xact.read_xwb(os.path.join(xact_dir, n + '.xwb')) for n in banks]
    size = [wave_table(os.path.join(xact_dir, n + '.xwb')) for n in banks]
    curves = curves_of(os.path.join(xact_dir, 'FarmerSounds.xgs'))
    lower = {c.lower(): c for c in cues}
    want = {c for c, v in cues.items() if any(e[7] in (2, 4) for e in v)} | {'cricketsAmbient'}   # AmbientLocationSounds'; filed under Sound
    need = asked(staging)
    lost = sorted(c for c in need if c.lower() not in lower)
    want |= {lower[c.lower()] for c in need if c.lower() in lower}
    os.makedirs(out, exist_ok=True)
    rows, used, files, left = [], [], {}, []
    for cue in sorted(want):
        vs, so = cues[cue], sounds[cue]
        assert len(vs) == len(so) and len(cue.encode()) < 32, cue
        for (bank, track, lo, hi, glo, ghi, _, cat), o in zip(vs, so):
            loops, mode, hz, q, cv = sound_extra(b, o)
            cv = [c for c in cv if curves[c][0] != 'Pitch']           # playSound always sets Pitch to its middle: no change
            if lo or hi or glo != ghi or any(curves[c][0] not in VARS or curves[c][1] not in (0, 3, 4) for c in cv):
                left.append(cue); break
            for c in cv:
                if c not in used: used.append(c)
            n, ls, ll = size[bank][track]
            assert not loops or (ls == 0 and ll in (0, n)), '%s: an inner loop region' % cue
            music = cat != 4 and not mode
            wave = bank << 12 | (not music) << 11 | (loops > 0) << 10 | track
            files.setdefault(wave, (bank, track, n, loops > 0, music))
            rows.append(struct.pack('<32s3H2B2H4b', cue.encode(), wave, loops, round(glo * 4096), CATS.get(cat, 0) | (u8(b, o) & 0x10) << 3, mode, hz, q,
                                    *([used.index(c) for c in cv] + [-1] * 4)[:4]))
    total = secs = 0
    longest = sorted(files.items(), key=lambda f: (-f[1][2], f[0]))
    for wave, (bank, track, n, loop, music) in longest[part::parts]:
        count, ch, body = (song if music else encode)(waves[bank][track], n, loop)
        with open(os.path.join(out, '%05d.%s' % (wave, 'mp3' if music else 'adp')), 'wb') as f:
            f.write((struct.pack('<4s4I', b'SMP3', count, RATE, mp3.SLOT, ch) if music else struct.pack('<4s4I', b'SADP', count, RATE, BLOCK, ch)).ljust(BLOCK, b'\0') + body)
        total += BLOCK + len(body); secs += count / RATE
    print('%d waves, %.0f min, %.1f MB' % (len(longest[part::parts]), secs / 60, total / 1e6))
    if part: return
    places(out, staging)
    jukebox(out, staging)
    idx = b'TRK1' + struct.pack('<2H', len(rows), len(used)) + b''.join(rows)
    for c in used:
        var, par, pts = curves[c]
        assert len(pts) <= 16
        idx += struct.pack('<4B', VARS[var], par, len(pts), 0) + b''.join(struct.pack('<2f', *p) for p in pts).ljust(128, b'\0')
    with open(os.path.join(out, 'tracks.bin'), 'wb') as f: f.write(idx)
    print('OK: %s: %d cues, %d waves' % (out, len({r[:32] for r in rows}), len(files)))
    if left: print('left out (pitch or volume that varies; sfx.bin plays such cues): %s' % ' '.join(sorted(set(left))))
    if lost: print('asked for by the data but not in the sound bank: %s' % ' '.join(lost))


if __name__ == '__main__':
    if len(sys.argv) not in (4, 5): sys.exit(__doc__)
    main(*sys.argv[1:4], *map(int, sys.argv[4].split('/') if len(sys.argv) > 4 else ()))
