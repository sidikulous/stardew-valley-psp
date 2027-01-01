# LAME 3.100

The encoder that makes the songs (`tools/sfx/make_tracks.py`). The files are those of `libmp3lame/` and `include/lame.h` of
[lame-3.100.tar.gz](https://lame.sourceforge.io) (sha256 `ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e`), without changes
and without the decoder and the parts in assembly. `config.h`, `mp3.py` and this file are ours.

LAME has its own licence, the GNU Library General Public License (`COPYING`). It is a library of its own, `liblame`, which you can replace.
