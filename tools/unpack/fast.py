"""fast.c, sound.c and cells.c as a library: the parts of the conversion that are too slow in Python. The converter app brings it along, else gcc makes it
at the first use, as it does for tools/lame."""
import ctypes, os, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def library(folder, name, src, flags):
    """loads a library of C files, and makes it before if it is not there or too old"""
    lib = folder / (name + {'win32': '.dll', 'darwin': '.dylib'}.get(sys.platform, '.so'))
    if not getattr(sys, 'frozen', False) and not (lib.is_file() and lib.stat().st_mtime >= max(f.stat().st_mtime for f in src)):
        new = lib.with_name(f'{lib.name}.{os.getpid()}')          # several converters may start at once
        subprocess.run(['gcc', '-O2', '-ffp-contract=off', '-shared', '-fPIC', *flags, '-o', str(new), *map(str, src), '-lm'] + ['-static'] * (sys.platform == 'win32'), check=True)
        os.replace(new, lib)
    return ctypes.CDLL(str(lib))


FAST = library(HERE, 'libfast', [HERE / 'fast.c', HERE / 'sound.c', HERE / 'cells.c'], ['-fvisibility=hidden'])
FAST.xnb_lzx.argtypes = ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32
FAST.xnb_plain_colours.argtypes = ctypes.c_char_p, ctypes.c_uint32
FAST.ms_adpcm.argtypes = ctypes.c_char_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int, ctypes.c_char_p
FAST.sound_mix.argtypes = ctypes.c_char_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_char_p
FAST.sound_rate.argtypes = ctypes.c_char_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32
FAST.sound_peak.argtypes = ctypes.c_char_p, ctypes.c_uint32
FAST.ima_adpcm.argtypes = FAST.ima_blocks.argtypes = ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p
FAST.stx8_index.argtypes = ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p
FAST.stxc.argtypes = ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_char_p
FAST.ms_adpcm.restype = ctypes.c_uint32
FAST.xnb_plain_colours.restype = FAST.ima_adpcm.restype = FAST.sound_mix.restype = FAST.stx8_index.restype = None


def lzx(data, total):
    """the content of a compressed .xnb file, None if it is damaged"""
    out = ctypes.create_string_buffer(total)
    return out.raw if FAST.xnb_lzx(data, len(data), out, total) else None


def plain_colours(data):
    out = ctypes.create_string_buffer(data, len(data))
    FAST.xnb_plain_colours(out, len(data) // 4)
    return out.raw


# sounds: 16 bit samples as bytes
def ms_adpcm(data, block, channels):
    """the samples of an MS ADPCM wave, the channels in turn"""
    out = ctypes.create_string_buffer(4 * len(data))
    return ctypes.string_at(out, 2 * channels * FAST.ms_adpcm(data, len(data), block, channels, out))


def mix(pcm, side=False):
    """the middle (L + R) / 2 of stereo samples, or the side (L - R) / 2"""
    out = ctypes.create_string_buffer(len(pcm) // 2)
    FAST.sound_mix(pcm, len(pcm) // 4, side, out)
    return out.raw


def peak(pcm): return FAST.sound_peak(pcm, len(pcm) // 2)


def rate(pcm, have, want):
    """one channel at another sample rate"""
    if have == want: return pcm
    n = len(pcm) // 2
    m = -(-n * want // have)
    out = ctypes.create_string_buffer(2 * m)
    if not FAST.sound_rate(pcm, n, have, want, out, m): raise MemoryError
    return out.raw


def ima_adpcm(pcm):
    """4 bits for each sample, the first in the low half of a byte; starts from 0"""
    out = ctypes.create_string_buffer((len(pcm) // 2 + 1) // 2)
    FAST.ima_adpcm(pcm, len(pcm) // 2, out)
    return out.raw


def ima_blocks(pcm):
    """blocks of 1024 bytes for 2041 samples each"""
    out = ctypes.create_string_buffer(-(-len(pcm) // 4082) * 1024)
    if not FAST.ima_blocks(pcm, len(pcm) // 2, out): raise MemoryError
    return out.raw


# pictures: RGBA bytes
def stx8_index(px, pal):
    out = ctypes.create_string_buffer(len(px) // 4)
    FAST.stx8_index(px, len(px) // 4, pal, len(pal) // 4, out)
    return out.raw


def stxc(px, w, h, tiles):
    """(palettes, the rest of an STXC page), (0, None) if it can't be one"""
    size = -(-w // 16) * -(-h // 16) + w * h
    out = ctypes.create_string_buffer(254 * 1024 + size)
    n = FAST.stxc(px, w, h, tiles, out)
    return n, ctypes.string_at(out, 1024 * n + size) if n else None

