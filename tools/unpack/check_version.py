#!/usr/bin/env python3
"""check_version.py: checks that a Content folder is from the supported version of the game.

  python3 tools/unpack/check_version.py CONTENT      the exit code is 1 if the folder is not correct

The port reproduces the rules of one version of the game, and its converters read the files of that version. Files from a
different version can convert without an error and cause incorrect behavior. files.txt has the checksum (MD5) and the name of
each file of that version that the converters can read. This script compares them, and thus also finds mods and damaged files."""
import hashlib, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VERSION = '1.6.15 (build 24356)'
FILES = Path(__file__).with_name('files.txt')


def known():
    return [line.split(' ', 1) for line in FILES.read_text(encoding='utf-8').splitlines()]


def count():
    return len(known())


def main(content, report=lambda part: None, stop=lambda: False):
    """["missing: <name>" or "changed: <name>"]. report(part of 1)"""
    files = known()

    def look(entry):
        md5, name = entry
        p = content / name
        if stop(): return None
        if not p.is_file(): return f'missing: {name}'
        return f'changed: {name}' if hashlib.md5(p.read_bytes()).hexdigest() != md5 else None
    bad = []
    with ThreadPoolExecutor(4) as pool:
        for i, b in enumerate(pool.map(look, files)):
            if i % 50 == 0: report(i / len(files))
            if b: bad.append(b)
    return bad


if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    bad = main(Path(sys.argv[1]))
    if bad: sys.exit('\n'.join(bad[:20] + ([f'... and {len(bad) - 20} more'] if len(bad) > 20 else [])))
    print(f'Stardew Valley {VERSION}: all files are correct')
