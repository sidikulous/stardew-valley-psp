"""The songs as MP3 frames, by LAME. Its library is made like that of fast.py."""
import ctypes, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'unpack'))
import fast

HERE = Path(__file__).resolve().parent
LAME = fast.library(HERE, 'liblame', sorted(HERE.glob('*.c')), ['-w', '-DHAVE_CONFIG_H', '-I' + str(HERE)])
RATE, KBPS, PER, SLOT = 44100, 128, 1152, 418      # samples and most bytes of a frame: 417 or 418
DELAY = 576 + 529                                  # samples that come out before the first of the song: LAME's, and every decoder's
OPTIONS = dict(in_samplerate=RATE, num_channels=2, brate=KBPS, quality=3, mode=1, bWriteVbrTag=0, scale=1.0)
LAME.lame_init.restype = ctypes.c_void_p
for name, value in OPTIONS.items(): getattr(LAME, 'lame_set_' + name).argtypes = ctypes.c_void_p, type(value) is float and ctypes.c_float or ctypes.c_int
for name in ('init_params', 'get_encoder_delay', 'close'): getattr(LAME, 'lame_' + name).argtypes = ctypes.c_void_p,
LAME.lame_encode_buffer_interleaved.argtypes = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int
LAME.lame_encode_flush.argtypes = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int


def frames(pcm):
    """stereo samples of 44100 Hz, 16 bits -> [the frames]"""
    lame, n = LAME.lame_init(), len(pcm) // 4
    try:
        for name, value in OPTIONS.items(): getattr(LAME, 'lame_set_' + name)(lame, value)
        if LAME.lame_init_params(lame) < 0 or LAME.lame_get_encoder_delay(lame) + 529 != DELAY: raise RuntimeError('LAME')
        out = ctypes.create_string_buffer(n * 5 // 4 + 7200)
        size = LAME.lame_encode_buffer_interleaved(lame, pcm, n, out, len(out))
        data = ctypes.string_at(out, size)
        data += ctypes.string_at(out, LAME.lame_encode_flush(lame, out, len(out)))
    finally: LAME.lame_close(lame)
    found, at = [], 0
    while at < len(data):
        if data[at:at + 2] != b'\xff\xfb' or data[at + 2] & 0xFC != 0x90: raise RuntimeError('not a frame of %d kbit/s' % KBPS)
        size = SLOT - 1 + (data[at + 2] >> 1 & 1)
        found.append(data[at:at + size])
        at += size
    return found

