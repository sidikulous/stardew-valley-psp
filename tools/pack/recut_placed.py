#!/usr/bin/env python3
"""The sheets placed things draw from that no other cut packs (Craftables, Cursors and animations come from recut_items /
pack_all / recut): the fences and the floors, whole, under their own names (art("Fence1"), art("Flooring_winter")):
  LooseSprites/Fence1, Fence2, Fence3, Fence5   (Data/Fences Texture: wood + gate, stone, iron, hardwood)
  TerrainFeatures/Flooring, Flooring_winter     (Data/FloorsAndPaths Texture / WinterTexture)
usage: recut_placed.py [staging_dir] [assets_dir]   (missing inputs are skipped)"""
import sys
from pathlib import Path
from pack_texture import pack_texture

SHEETS = ['LooseSprites/Fence1', 'LooseSprites/Fence2', 'LooseSprites/Fence3', 'LooseSprites/Fence5',
          'TerrainFeatures/Flooring', 'TerrainFeatures/Flooring_winter']


def recut(stg, out):
    stg, out = Path(stg), Path(out)
    written = []
    for s in SHEETS:
        png = stg / f'art/{s}.png'
        written.extend(pack_texture(png, out, None))
    return written


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    a = sys.argv[1:]
    print(len(recut(a[0] if a else root / 'tools/staging', a[1] if len(a) > 1 else root / 'assets')), 'files')
