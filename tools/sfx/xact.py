"""Minimal XACT3 reader (XSB v43 sound bank + XWB v46 wave bank) — just enough to pull
one-shot SFX: cue name -> (wavebank, track) -> raw entry -> samples.
Layouts follow the public XACT3 format (as read by MonoGame/FAudio)."""
import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'unpack'))
import fast

def u8(b, o): return b[o]
def u16(b, o): return struct.unpack_from('<H', b, o)[0]
def u32(b, o): return struct.unpack_from('<I', b, o)[0]

def _cstr(b, o):
    return b[o:b.index(b'\0', o)].decode('ascii', 'replace')

def gain(byte):
    """XACT volume byte -> linear (180 = 0 dB)."""
    db = (-96.0 - 67.7385212334047) / (1 + (byte / 80.1748600297963) ** 0.432254984608615) + 67.7385212334047
    return 10 ** (db / 20)

def _s16(b, o): return struct.unpack_from('<h', b, o)[0]

def _sound_info(b, off):
    """[(bank, track, cents_lo, cents_hi, gain_lo, gain_hi, loops, category)]: one per wave the sound may play.
    Of a sound with several clips this is the last one: they all start at once, and MonoGame's Cue.PlaySoundInstance
    stops the sound before it, so only the last is ever heard."""
    cat = u16(b, off + 1)                      # the settings file's order: Global, Default, Music, Sound, Ambient, Footsteps
    flags, vol, pitch = u8(b, off), gain(u8(b, off + 3)), _s16(b, off + 4)
    p = off + 9
    if not flags & 1:
        return [(u8(b, p + 2), u16(b, p), pitch, pitch, vol, vol, False, cat)]
    return _clip_info(b, clip_at(b, off), vol, pitch, cat)

def clip_at(b, off):
    """where the (last) clip of a complex sound is described: u8 volume, u32 events, u16 filter, u16 filter Hz"""
    flags, n, p = u8(b, off), u8(b, off + 9), off + 10
    if flags & 0x0E: p += u16(b, p)
    if flags & 0x10: p += 7
    return p + 9 * (n - 1)

def _clip_info(b, p, sound_vol, pitch, cat):
    vol = sound_vol * gain(u8(b, p))
    clip = u32(b, p + 1)
    info, e = u32(b, clip + 1), clip + 1 + 6
    eid = info & 0x1F
    lo = hi = pitch
    vlo = vhi = vol
    if eid in (1, 4):
        waves, loops, var = [(u8(b, e + 4), u16(b, e + 2))], u8(b, e + 5), e + 10
    elif eid in (3, 6):
        loops, var = u8(b, e + 2), None
        waves = [(u8(b, e + 15 + 5 * k + 2), u16(b, e + 15 + 5 * k)) for k in range(u16(b, e + 7))]
    else:
        return []
    if eid == 4:                               # min/max pitch, min/max volume, filter (4 floats), flags
        how = u16(b, var + 22)
        if how & 0x1000: lo, hi = pitch + _s16(b, var), pitch + _s16(b, var + 2)
        if how & 0x2000: vlo, vhi = sound_vol * gain(u8(b, var + 4)), sound_vol * gain(u8(b, var + 5))   # instead of the clip's own
    return [w + (min(lo, hi), max(lo, hi), min(vlo, vhi), max(vlo, vhi), loops > 0, cat) for w in waves]

def read_variants(path):
    """-> {cue: [_sound_info entries of every variant]}"""
    b = open(path, 'rb').read()
    nsimple, ncomplex, ncues = u16(b, 0x13), u16(b, 0x15), u16(b, 0x19)
    simple_off, complex_off, names_off = u32(b, 0x22), u32(b, 0x26), u32(b, 0x42)
    names = [_cstr(b, u32(b, names_off + 6 * i)) for i in range(ncues)]
    cues = {names[i]: _sound_info(b, u32(b, simple_off + 5 * i + 1)) for i in range(nsimple)}
    for i in range(ncomplex):
        o = complex_off + 15 * i
        if u8(b, o) & 4:
            cues[names[nsimple + i]] = _sound_info(b, u32(b, o + 1))
            continue
        vt = u32(b, o + 1)
        n, kind, e, out = u16(b, vt), (u16(b, vt + 2) >> 3) & 7, vt + 8, []
        for _ in range(n):
            if kind == 0: out.append((u8(b, e + 2), u16(b, e), 0, 0, 1.0, 1.0, False, 3))
            else: out += _sound_info(b, u32(b, e))
            e += {0: 5, 1: 6, 3: 16, 4: 5}[kind]
        cues[names[nsimple + i]] = out
    return cues

def _sound_tracks(b, off):
    """First PlayWave (wavebank, track) of a sound; complex sounds -> first clip's first event."""
    flags = u8(b, off)
    p = off + 1 + 2 + 1 + 2 + 1 + 2            # flags, category, volume, pitch, priority, entry len
    if not flags & 1:                          # simple sound: one wave
        return [(u8(b, p + 2), u16(b, p))]
    nclips = u8(b, p); p += 1
    if flags & 0x0E: p += u16(b, p)            # RPC table
    if flags & 0x10: p += 7                    # DSP
    out = []
    for _ in range(nclips):
        clip = u32(b, p + 1); p += 1 + 4 + 4   # volume, clip offset, filter
        nev = u8(b, clip); e = clip + 1
        for _ in range(nev):
            info = u32(b, e); e += 4 + 2       # event info, random offset
            eid = info & 0x1F
            if eid in (1, 4):                  # PlayWave (+fx variation): unk, flags, track u16, bank u8
                out.append((u8(b, e + 4), u16(b, e + 2)))
            elif eid in (3, 6):                # PlayWave track variation: ..., ntracks u16 @+7, list @+15
                for k in range(u16(b, e + 7)):
                    t = e + 15 + 5 * k
                    out.append((u8(b, t + 2), u16(b, t)))
            break  # no sound of the game has a second event in a clip
    return out

def read_xsb(path):
    """-> (wavebank_names, {cue: [(bank_idx, track), ...]})"""
    b = open(path, 'rb').read()
    assert b[:4] == b'SDBK' and u16(b, 6) == 43, 'not an XACT3 v43 sound bank'
    nsimple, ncomplex, ncues = u16(b, 0x13), u16(b, 0x15), u16(b, 0x19)
    nbanks = u8(b, 0x1B)
    simple_off, complex_off = u32(b, 0x22), u32(b, 0x26)
    var_off, bank_names_off = u32(b, 0x32), u32(b, 0x3A)
    hashvals_off = u32(b, 0x42)
    banks = [_cstr(b, bank_names_off + 64 * i) for i in range(nbanks)]
    names = [_cstr(b, u32(b, hashvals_off + 6 * i)) for i in range(ncues)]
    cues = {}
    for i in range(nsimple):
        cues[names[i]] = _sound_tracks(b, u32(b, simple_off + 5 * i + 1))
    for i in range(ncomplex):
        o = complex_off + 15 * i
        flags = u8(b, o)
        if flags & 4:
            waves = _sound_tracks(b, u32(b, o + 1))
        else:                                  # variation table: all variants
            vt = u32(b, o + 1)
            n, vflags = u16(b, vt), u16(b, vt + 2)
            kind, e = (vflags >> 3) & 7, vt + 8
            size = {0: 5, 1: 6, 3: 16, 4: 5}[kind]
            waves = []
            for _ in range(n):
                if kind == 0: waves.append((u8(b, e + 2), u16(b, e)))
                else:         waves += _sound_tracks(b, u32(b, e))
                e += size
        cues[names[nsimple + i]] = waves
    return banks, cues

def read_xwb(path):
    """-> list of (tag, channels, rate, block_align, bits16, data_bytes)"""
    f = open(path, 'rb')
    h = f.read(0x34)
    assert h[:4] == b'WBND' and u32(h, 4) == 46, 'not an XACT3 v46 wave bank'
    seg = [struct.unpack_from('<II', h, 12 + 8 * i) for i in range(5)]
    f.seek(seg[0][0]); bd = f.read(seg[0][1])
    assert u32(bd, 0) & 0x20000 == 0, 'compact wave bank not supported'
    n, esz = u32(bd, 4), u32(bd, 0x48)
    f.seek(seg[1][0]); meta = f.read(n * esz)
    out = []
    for i in range(n):
        fmt, off, ln = struct.unpack_from('<III', meta, i * esz + 4)
        tag, ch, rate = fmt & 3, (fmt >> 2) & 7, (fmt >> 5) & 0x3FFFF
        align, bits16 = (fmt >> 23) & 0xFF, fmt >> 31
        out.append((tag, ch, rate, align, bits16, (f, seg[4][0] + off, ln)))
    return out

def samples(entry):
    """a wave-bank entry as 16 bit samples (bytes): all channels in turn"""
    tag, ch, _, align, bits16, (f, off, ln) = entry
    f.seek(off); data = f.read(ln)
    if tag == 2: return fast.ms_adpcm(data, (align + 22) * ch, ch)         # XACT stores the size of a block for one channel, less 22
    if tag == 0 and bits16: return data
    if tag == 0: return struct.pack('<%dh' % ln, *((b - 128) << 8 for b in data))
    raise ValueError('unsupported wave format tag %d (XMA/WMA)' % tag)


def channel(entry, side=False):
    """one channel: the middle of a stereo wave, or its side"""
    pcm = samples(entry)
    return fast.mix(pcm, side) if entry[1] == 2 else pcm
