#!/usr/bin/env python3
"""update.py: EBOOT.PBP as its own download, for players who have the game and only need the new program.

  python3 tools/converter/update.py PROGRAM OUT

PROGRAM is the built EBOOT.PBP, which has no icon because the game's picture belongs to the game. This one gets the converter's."""
import io, sys
from pathlib import Path
from PIL import Image

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parents[1])]
from convert import with_icon
from icon import draw


def icon():
    im = Image.new('RGB', (144, 80), '#3f8f4a')                            # the size of ICON0.PNG
    small = draw(64)
    im.paste(small, (40, 8), small)
    out = io.BytesIO()
    im.save(out, 'PNG')
    return out.getvalue()


if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    Path(sys.argv[2]).write_bytes(with_icon(Path(sys.argv[1]).read_bytes(), icon()))
