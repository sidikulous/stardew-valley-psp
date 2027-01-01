#!/usr/bin/env python3
"""build.py: packs the converter app for the system that it runs on. .github/workflows/converter.yml runs it on each system.

  python3 tools/converter/build.py --program DIR [--out DIR]

--program: the folder with the built EBOOT.PBP and vram4.prx. Needs the packages of requirements.txt, and squashfs-tools on Linux.
Result: a .zip for Windows, a .dmg for macOS, an .AppImage for Linux."""
import argparse, ast, hashlib, os, platform, shutil, subprocess, sys, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
sys.path[:0] = [str(HERE), str(TOOLS), str(TOOLS / 'unpack')]
import convert, icon

NAME = 'Stardew-Valley-PSP-Converter'
VERSION = (HERE / 'VERSION').read_text(encoding='utf-8').strip()
FOLDERS = 'unpack', 'pack', 'sfx', 'lame', 'pcsave'
NOT = '__pycache__', 'test', '*test.py', 'check.py', 'decode.py', 'tables.py', 'README.md'       # only for the development
RUNTIME = 'https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-'       # starts an AppImage on each Linux system
RUNTIMES = {'x86_64': '2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d', 'aarch64': '00cbdfcf917cc6c0ff6d3347d59e0ca1f7f45a6df1a428a0d6d8a78664d87444'}


def modules():
    """what the converters import: they go in as files, so PyInstaller doesn't see it"""
    out, own = {'PIL.PngImagePlugin'}, {f.stem for d in FOLDERS for f in (TOOLS / d).glob('*.py')}
    for f in [*(f for d in FOLDERS for f in (TOOLS / d).glob('*.py') if not any(f.match(n) for n in NOT)), HERE / 'selftest.py']:
        for n in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
            if isinstance(n, ast.Import): out.update(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom) and n.module == 'PIL': out.update(f'PIL.{a.name}' for a in n.names)
            elif isinstance(n, ast.ImportFrom): out.add(n.module)
    return sorted(m for m in out if m.split('.')[0] not in own)


def slim(app):
    """Linux: takes out what Qt brings for other uses, above all GTK, which must come from the system or not at all"""
    qt = app / '_internal/PySide6/Qt'
    shutil.rmtree(qt / 'translations', ignore_errors=True)
    for d in ('egldeviceintegrations', 'generic', 'imageformats', 'iconengines'): shutil.rmtree(qt / 'plugins' / d, ignore_errors=True)
    drop = [f for f in (qt / 'plugins/platforms').iterdir() if f.stem not in ('libqxcb', 'libqwayland', 'libqoffscreen')] + [qt / 'plugins/platformthemes/libqgtk3.so']
    drop += [f for n in ('gtk', 'gdk', 'atk', 'atspi', 'epoxy', 'cairo', 'pango', 'thai', 'datrie', 'Qt6Egl', 'Qt6Svg', 'Qt6Network') for p in (app / '_internal', qt / 'lib') for f in p.glob(f'lib{n}*')]
    for f in drop: f.unlink(missing_ok=True)


def appimage(app, work, out):
    machine = platform.machine()
    root = work / 'AppDir'
    shutil.copytree(app, root / 'app', symlinks=True)
    icon.draw(256).save(root / 'converter.png')
    (root / 'converter.desktop').write_text(f'[Desktop Entry]\nType=Application\nName={NAME.replace("-", " ")}\nExec=AppRun\nIcon=converter\nCategories=Utility;\n', encoding='utf-8')
    run = root / 'AppRun'
    run.write_text(f'#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/app/{NAME}" "$@"\n', encoding='utf-8')
    run.chmod(0o755)
    runtime = urllib.request.urlopen(RUNTIME + machine, timeout=120).read()
    if hashlib.sha256(runtime).hexdigest() != RUNTIMES[machine]: sys.exit('The checksum of the AppImage runtime is not correct.')
    subprocess.run(['mksquashfs', str(root), str(work / 'app.squashfs'), '-root-owned', '-noappend', '-quiet', '-no-progress', '-comp', 'zstd', '-b', '1M'], check=True)
    result = out / f'{NAME}-{VERSION}-Linux-{machine}.AppImage'       # an AppImage is the runtime and a squashfs picture of AppDir, one after the other
    result.write_bytes(runtime + (work / 'app.squashfs').read_bytes())
    result.chmod(0o755)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--program', type=Path, required=True); p.add_argument('--out', type=Path, default=convert.ROOT / 'dist/converter')
    a = p.parse_args()
    import mp3                                 # makes the two libraries, if they are not there
    out = a.out.resolve()
    work = out / 'work'
    shutil.rmtree(work, ignore_errors=True)
    tools = work / 'tools'
    for d in FOLDERS: shutil.copytree(TOOLS / d, tools / d, ignore=shutil.ignore_patterns(*NOT))
    if not (tools / 'sfx/cues.txt').exists():
        (tools / 'sfx/cues.txt').write_bytes(subprocess.check_output([sys.executable, '-X', 'utf8', str(TOOLS / 'sfx/make_sfx.py'), '--cues']).replace(b'\r\n', b'\n'))
    (tools / 'converter').mkdir()
    shutil.copy(HERE / 'selftest.py', tools / 'converter')
    program = work / 'program'
    program.mkdir()
    for n in convert.PROGRAM: shutil.copy(a.program / n, program)
    icon.draw(1024 if convert.MAC else 256).save(work / 'icon.png')
    data = {tools: 'tools', program: 'program', HERE / 'VERSION': '.', HERE / 'pixelify.ttf': '.', HERE / 'pixelify-OFL.txt': 'licenses', convert.ROOT / 'LICENSE': 'licenses', TOOLS / 'lame/COPYING': 'licenses/lame'}
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--windowed', '--name', NAME, '--icon', str(work / 'icon.png'),
                    '--python-option', 'X utf8=1', '--paths', str(TOOLS), '--distpath', str(work / 'dist'), '--workpath', str(work / 'build'), '--specpath', str(work),
                    *(x for s, d in data.items() for x in ('--add-data', f'{s}{os.pathsep}{d}')), *(x for m in modules() for x in ('--hidden-import', m)),
                    *(x for m in ('tkinter', 'PySide6.QtNetwork', 'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtSvg', 'PySide6.QtOpenGL', 'numpy') for x in ('--exclude-module', m)),
                    *(['--osx-bundle-identifier', 'com.sidikulous.stardew-valley-psp-converter'] if convert.MAC else []), str(HERE / 'app.py')], check=True)
    app = work / 'dist' / NAME
    if convert.WINDOWS: result = Path(shutil.make_archive(str(out / f'{NAME}-{VERSION}-Windows'), 'zip', work / 'dist', NAME))
    elif convert.MAC:
        result = out / f'{NAME}-{VERSION}-macOS-{"Apple" if platform.machine() == "arm64" else "Intel"}.dmg'
        disk = work / 'disk'
        disk.mkdir()
        subprocess.run(['ditto', str(app) + '.app', str(disk / f'{NAME}.app')], check=True)
        (disk / 'Applications').symlink_to('/Applications')
        subprocess.run(['hdiutil', 'create', '-volname', 'PSP Converter', '-srcfolder', str(disk), '-format', 'UDZO', '-ov', str(result)], check=True)
    else:
        slim(app)
        result = appimage(app, work, out)
    print(f'{result}: {result.stat().st_size / 1e6:.0f} MB, sha256 {hashlib.sha256(result.read_bytes()).hexdigest()}')


if __name__ == '__main__': main()
