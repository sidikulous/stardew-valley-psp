#!/usr/bin/env python3
"""convert.py: makes the game for the PSP from your own copy of Stardew Valley 1.6.15. The converter app (tools/converter) and setup.sh use it.

  python3 tools/convert.py GAME TARGET [--program DIR] [--jobs N]
      the complete game. GAME: the folder of Stardew Valley. TARGET: the folder that gets the folder "Stardew Valley".
      DIR has the built EBOOT.PBP and vram4.prx (default: this repository)
  python3 tools/convert.py --check GAME          only checks the game files
  python3 tools/convert.py --data GAME           only converts, to tools/staging, assets and assets.pak of this repository
  python3 tools/convert.py --farm SAVE TARGET    a saved farm of the PC (its folder) for the PSP game. TARGET as above
  python3 tools/convert.py --install TARGET      copies the program and, if they are not there yet, the converted data of this repository

Each step is a tool of its own (tools/unpack, tools/pack, tools/sfx) in its own process. Steps that don't need each other run at the same time."""
import argparse, hashlib, io, json, os, platform, re, runpy, shutil, struct, subprocess, sys, tempfile, time, traceback
from dataclasses import dataclass, field
from pathlib import Path

APP = getattr(sys, 'frozen', False)            # packaged by tools/converter/build.py
ROOT = Path(sys._MEIPASS) if APP else Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
sys.path[:0] = [str(TOOLS / 'unpack'), str(TOOLS / 'lame')]
import check_version
from replace import replace

NAME = 'Stardew Valley'                        # the folder of the game, to be copied to PSP/GAME on the memory stick
PROGRAM = 'EBOOT.PBP', 'vram4.prx'
WORK_ROOM, GAME_ROOM = 1500 << 20, 400 << 20   # the working files of a conversion, and the result
WINDOWS, MAC = sys.platform == 'win32', sys.platform == 'darwin'
LANGUAGES = 'hu zh ja ko ru de es fr it pt tr'.split()       # the others wait for a part of the Hungarian one; then those that take the longest
MUSIC_PARTS = 24


class Problem(Exception):
    """something that the user can correct. The text says what and how"""


class Stopped(Exception):
    pass


# ---- the copy of the game

def content_of(path):
    """the Content folder for whatever the user picked: the game's folder, a file in it, Content itself, the app on a Mac"""
    path = Path(path).expanduser()
    if not path.exists(): raise Problem(f'This folder does not exist: {path}')
    for at in (path if path.is_dir() else path.parent, *list(path.parents)[:4]):
        for c in (at, at / 'Content', at / 'Contents/Resources/Content', at / 'Resources/Content', at / 'game/Content', at / 'Stardew Valley/Content',
                  at / 'Stardew Valley.app/Contents/Resources/Content'):
            if (c / 'XACT').is_dir() and (c / 'Data').is_dir(): return c
    raise Problem('This is not the folder of Stardew Valley. Select the folder that contains the game. In Steam: right-click the game, then Manage > Browse local files.')


def version_of(content):
    """the version in the game's own list of its parts, "" if there is none"""
    for d in (content.parent, content.parent.parent / 'MacOS'):
        f = d / 'Stardew Valley.deps.json'
        if f.is_file() and (m := re.search(r'"Stardew Valley/([\d.]+)"', f.read_text(encoding='utf-8', errors='replace'))): return m[1]
    return ''


def check_game(content, report=lambda part: None, stop=lambda: False):
    """compares each file with the list of version 1.6.15"""
    bad = check_version.main(content, report, stop)
    if stop(): raise Stopped
    if not bad: return
    version = version_of(content)
    if version and not version.startswith('1.6.15.'):
        raise Problem(f'This is Stardew Valley {version}. The PSP game needs version 1.6.15. Update the game, or select version 1.6.15 in Steam or GOG.')
    lost = [b for b in bad if b.startswith('missing: ')]
    if len(bad) > check_version.count() // 4 and not version:
        raise Problem('These game files are not from version 1.6.15 for the PC. Install version 1.6.15 for Windows, macOS or Linux.')
    text = f'{len(lost)} game files are missing' if len(lost) == len(bad) else f'{len(bad)} game files are different from the original'
    raise Problem(f'{text}, for example {bad[0].split(": ", 1)[1]}. Mods that replace game files cause this. '
                  'Repair the game: in Steam, right-click the game, then Properties > Installed Files > Verify integrity. In GOG Galaxy: Manage installation > Verify / Repair.')


# ---- where the game goes

def target_of(path):
    """the folder of the game: NAME in the folder that the user picked"""
    path = Path(os.path.abspath(Path(path).expanduser()))
    return path if path.name.lower() == NAME.lower() else path / NAME


def _exists_above(path):
    while not path.exists(): path = path.parent
    return path


def _size(path):
    return sum(f.stat().st_size for f in path.rglob('*') if f.is_file()) if path.is_dir() else 0


def check_target(target, content):
    """that the game can be written there"""
    base = _exists_above(target)
    if not base.is_dir(): raise Problem(f'{base} is a file. Select a folder.')
    game = content.resolve().parent
    if target.resolve() == game or target.is_dir() and target.samefile(game): raise Problem('Your copy of Stardew Valley is in this folder. Select a different folder.')
    if game in target.resolve().parents: raise Problem('This folder is inside your copy of Stardew Valley. Select a different folder.')
    if target.is_dir() and any(f.suffix != '.farm' for f in target.iterdir()) and not (target / PROGRAM[0]).is_file():
        raise Problem(f'The folder {target} contains other files. Select a different folder.')
    try:
        with tempfile.TemporaryFile(dir=base): pass
    except OSError:
        raise Problem(f'It is not possible to write to {base}. Select a different folder.') from None
    room(base, GAME_ROOM - _size(target), 'the game')


def room(at, need, what):
    free = shutil.disk_usage(at).free
    if free < need: raise Problem(f'There is not enough free space for {what} on {at}: {free >> 20} MB are free, {need >> 20} MB are necessary.')


def work_place():
    """where the working files go. /tmp is in memory on some Linux systems"""
    return Path('/var/tmp') if os.access('/var/tmp', os.W_OK) and not MAC else Path(tempfile.gettempdir())


# ---- the conversion

class Work:
    """the folder of the converted data"""
    def __init__(self, folder, staging=None):
        self.staging, self.assets, self.pak = staging or folder / 'staging', folder / 'assets', folder / 'assets.pak'
        self.seen, self.log, self.icon = self.staging / 'seen', self.staging / 'log', self.staging / 'icon0.png'


@dataclass
class Step:
    name: str
    text: str                                  # what the user reads
    weight: float                              # seconds, for the progress
    command: list
    after: tuple = ()
    began: float = 0
    process: object = field(default=None, repr=False)


def steps(content, staging, assets, seen):
    unpack, pack, sfx, c, s, a = 'unpack/', 'pack/', 'sfx/', content, staging, assets
    out = [Step('english', 'Reading the pictures and texts', 4, [unpack + 'unpack.py', c, s]),
           Step('maps', 'Reading the maps', 5, [unpack + 'unpack_maps.py', c, s]),
           Step('icon', 'Making the icon', 1, [pack + 'make_icon.py', s], ('english',)),
           Step('pack', 'Converting the pictures, maps and texts', 14, [pack + 'pack_lang.py', s, a, seen], ('english', 'maps', 'read hu')),       # the English font takes some letters from the Hungarian one
           Step('sounds', 'Converting the sound effects', 6, [sfx + 'make_sfx.py', c / 'XACT', s, a / 'sfx.bin'], ('english',))]
    for ll in LANGUAGES:
        out += [Step(f'read {ll}', 'Reading the languages', 2, [unpack + 'unpack_lang.py', c, s, ll]),
                Step(f'pack {ll}', 'Converting the languages', 15, [pack + 'pack_lang.py', s, a, seen, ll], ('pack', f'read {ll}'))]
    out += [Step('read buttons', 'Reading the languages', 1, [unpack + 'unpack_lang.py', c, s, 'buttons']),
            Step('pack buttons', 'Converting the languages', 1, [pack + 'pack_lang.py', s, a, seen, 'buttons'], ('read buttons',))]
    out += [Step(f'music {i}', 'Converting the music', 11, [sfx + 'make_tracks.py', c / 'XACT', s, a / 'music', f'{i}/{MUSIC_PARTS}'], ('english', 'maps')) for i in range(MUSIC_PARTS)]
    return out


QUIET = 0x08000000                            # Windows: no console window


def tool(command):
    """how a tool of this folder is started: by Python, or by the converter app itself"""
    start = [sys.executable, '--step'] if APP else [sys.executable, '-B', '-X', 'utf8']
    return start + [str(TOOLS / command[0]), *map(str, command[1:])]


def run_tool(argv):
    """the other end of tool() in the converter app"""
    if sys.stdout is None: sys.stdout = sys.stderr = open(os.devnull, 'w')
    if not WINDOWS: os.nice(5)
    sys.argv = argv
    sys.path.insert(0, str(Path(argv[0]).parent))
    try: runpy.run_path(argv[0], run_name='__main__')
    except SystemExit as e:
        if isinstance(e.code, str): print(e.code); sys.exit(1)
        raise
    except BaseException:                      # not raised further: an app without a console would show it in a window
        sys.stdout.flush()                     # what went wrong comes last in the log
        traceback.print_exc()
        sys.exit(1)


def run(todo, log, report, stop, jobs):
    """the steps, as many at once as jobs, each as soon as those before it are done. report(part of 1, text)"""
    whole, done, used, now, waiting = sum(s.weight for s in todo), set(), 0, [], list(todo)
    try:
        while waiting or now:
            if stop(): raise Stopped
            for s in [s for s in waiting if done.issuperset(s.after)][:jobs - len(now)]:
                s.log = open(log / f'{s.name}.txt', 'wb')
                s.process = subprocess.Popen(tool(s.command), stdin=subprocess.DEVNULL, stdout=s.log, stderr=subprocess.STDOUT, creationflags=QUIET | 0x4000 if WINDOWS else 0)       # 0x4000: the user's other programs come first
                s.began = time.monotonic()
                waiting.remove(s)
                now.append(s)
            for s in [s for s in now if s.process.poll() is not None]:
                now.remove(s)
                s.log.close()
                if s.process.returncode:
                    raise RuntimeError(f'{s.name}: exit code {s.process.returncode}\n' + (log / f'{s.name}.txt').read_text(encoding='utf-8', errors='replace')[-3000:])
                used += time.monotonic() - s.began
                done.add(s.name)
            ready = sum(s.weight for s in todo if s.name in done)
            pace = used / ready if ready else 1            # seconds on this computer for one of ours
            part = ready + sum(s.weight * min(.9, (time.monotonic() - s.began) / (s.weight * pace)) for s in now)
            if now: report(part / whole, now[0].text)
            time.sleep(.1)
    finally:
        for s in now:
            s.process.kill()
            s.process.wait()
            s.log.close()


def convert_data(content, work, report, stop, jobs):
    for d in (work.assets / 'music', work.log): d.mkdir(parents=True, exist_ok=True)
    import mp3                                 # the two libraries are built here once, not by several steps at the same time
    began = time.time()
    run(steps(content, work.staging, work.assets, work.seen), work.log, report, stop, jobs)
    shutil.rmtree(work.seen, ignore_errors=True)
    for f in work.assets.rglob('*'):                # left from an earlier version
        if f.is_file() and f.stat().st_mtime < began - 2: f.unlink()
    r = subprocess.run(tool(['pack/make_pak.py', work.assets, work.pak]), capture_output=True, stdin=subprocess.DEVNULL, creationflags=QUIET if WINDOWS else 0)
    if r.returncode: raise RuntimeError('assets.pak: ' + (r.stdout + r.stderr).decode('utf-8', 'replace')[-3000:])


# ---- the game folder

def with_icon(eboot, png):
    """EBOOT.PBP with ICON0.PNG. The program comes without it, because the picture is from the game"""
    at = struct.unpack_from('<8I', eboot, 8)
    if eboot[:4] != b'\0PBP' or at[1] != at[2]: raise RuntimeError('EBOOT.PBP is damaged, or has an icon')
    return eboot[:8] + struct.pack('<8I', at[0], at[1], *(o + len(png) for o in at[2:])) + eboot[40:at[1]] + png + eboot[at[1]:]


def data_id():
    """changes with each change of the converters: the converted data of an older version is then not correct for this one"""
    h = hashlib.sha256()
    for d in ('unpack', 'pack', 'sfx', 'lame'):
        for f in sorted(p for p in (TOOLS / d).iterdir() if p.suffix in ('.py', '.txt', '.c', '.h') and p.name != 'cues.txt'): h.update(f.name.encode() + b'\0' + f.read_bytes())
    return h.hexdigest()


def up_to_date(target):
    """the note of a finished conversion, if its files are all there and right for this version. Then only the program needs to be copied"""
    try: note = json.loads((target / 'converted.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return None
    ok = note.get('data') == data_id() and all((target / n).is_file() and (target / n).stat().st_size == size for n, size in note['files'].items())
    return note if ok and (target / 'icon0.png').is_file() else None


def put(source, to, wrote, stop):
    """writes a file and reads it again. The old one stays until the new one is complete. source: a path, or the bytes"""
    to.parent.mkdir(parents=True, exist_ok=True)
    tmp, h = to.with_name(to.name + '.tmp'), hashlib.sha256()
    try:
        with open(tmp, 'wb') as g, (io.BytesIO(source) if isinstance(source, bytes) else open(source, 'rb')) as f:
            while b := f.read(1 << 20):
                if stop(): raise Stopped
                g.write(b)
                h.update(b)
                wrote(len(b))
            g.flush()
            os.fsync(g.fileno())
        with open(tmp, 'rb') as g:
            back = hashlib.sha256()
            while b := g.read(1 << 20): back.update(b)
        if back.digest() != h.digest(): raise Problem(f'{to} was not written correctly. The disk can be damaged.')
        replace(tmp, to)
    finally: tmp.unlink(missing_ok=True)


def songs(folder):
    """the music and ambience, which are not in assets.pak"""
    return sorted(f for f in folder.glob('*') if f.suffix in ('.mp3', '.adp'))


def install(program, target, work, report, stop):
    """the program and, if work is given, the converted data. Everything else in the folder stays: settings and logs"""
    icon = (work.icon if work else target / 'icon0.png').read_bytes()
    small = {PROGRAM[0]: with_icon((program / PROGRAM[0]).read_bytes(), icon), PROGRAM[1]: (program / PROGRAM[1]).read_bytes()}
    big = {'assets.pak': work.pak, **{f'assets/music/{f.name}': f for f in songs(work.assets / 'music')}} if work else {}
    whole, at = sum(map(len, small.values())) + sum(f.stat().st_size for f in big.values()), 0

    def wrote(n):
        nonlocal at
        at += n
        report(at / whole, 'Copying the game')
    if work:
        (target / 'converted.json').unlink(missing_ok=True)
        for f in songs(target / 'assets/music'):
            if f'assets/music/{f.name}' not in big: f.unlink()
        note = {'data': data_id(), 'files': {n: f.stat().st_size for n, f in big.items()}}
    for n, f in {**big, **small}.items(): put(f, target / n, wrote, stop)
    if work:
        put(icon, target / 'icon0.png', lambda n: None, stop)
        put(json.dumps(note, indent=1).encode(), target / 'converted.json', lambda n: None, stop)


def convert(content, target, program, report, stop=lambda: False, jobs=0):
    """everything: checks, conversion, copy. report(part of 1, text). -> only the program was new"""
    jobs = jobs or min(16, os.cpu_count() or 1)
    check_target(target, content)
    if up_to_date(target):
        install(program, target, None, report, stop)
        return True
    room(work_place(), WORK_ROOM + (GAME_ROOM if os.stat(work_place()).st_dev == os.stat(_exists_above(target)).st_dev else 0), 'the working files')
    check_game(content, lambda p: report(.03 * p, 'Checking the game files'), stop)
    with tempfile.TemporaryDirectory(prefix='sdwv-', dir=work_place(), ignore_cleanup_errors=True) as folder:
        work = Work(Path(folder))
        convert_data(content, work, lambda p, text: report(.03 + .87 * p, text), stop, jobs)
        install(program, target, work, lambda p, text: report(.9 + .1 * p, text), stop)
    return False


def finished(target, only_program):
    """what to do with the result"""
    what = f'Only {PROGRAM[0]} and {PROGRAM[1]} in the folder "{NAME}" are new. Copy them' if only_program else f'Copy the new folder "{NAME}"'
    return f'The game is complete. {what} to PSP/GAME{"/" + NAME if only_program else ""} on the memory stick of your PSP, or open {PROGRAM[0]} in PPSSPP.'


# ---- a farm of the PC (tools/pcsave)

def saves_folder():
    """where the PC game keeps its farms: the place where the window for selecting one opens. The folder is hidden on Windows"""
    at = Path(os.environ.get('APPDATA', Path.home())) if WINDOWS else Path.home() / '.config'
    at = at / 'StardewValley/Saves'
    return at if at.is_dir() else Path.home()


def farm(save, target=None):
    """reads a saved farm and, if there is a target, writes its farm file there. -> what tools/pcsave/convert.py says about it.
    In a process of its own: a large farm takes a second or two, and the window would stand still"""
    if target:
        if (target / 'Content').is_dir(): raise Problem('Your copy of Stardew Valley is in this folder. Select a different folder.')
        target.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(tool(['pcsave/convert.py', '--json', save, *([target] if target else [])]), capture_output=True, stdin=subprocess.DEVNULL, creationflags=QUIET if WINDOWS else 0)
    if r.returncode: raise RuntimeError('farm: ' + (r.stdout + r.stderr).decode('utf-8', 'replace')[-3000:])
    out = json.loads(r.stdout)
    if 'problem' in out: raise Problem(out['problem'])
    return out


def farm_is(f):
    """the farm in one line, so that the user sees that it is the right one"""
    return f'{f["farmer"]}, {f["farm"]} Farm, year {f["year"]}, {f["season"]} {f["day"]}, {f["money"]:,} g'


def farm_finished(f):
    return (f'The farm is ready. Copy {Path(f["file"]).name} from the folder "{NAME}" to PSP/GAME/{NAME} on the memory stick of your PSP. '
            'Then select Load in the game: the farm is there as a new one, and your other farms stay as they are.')


# ---- a report without the name of the user

def private(text, game=None, target=None):
    """the text of a problem for a public report: folders, user and computer have no names in it"""
    home = Path.home()
    for path, name in ((game, 'GAME'), (target, 'RESULT'), (ROOT, 'CONVERTER'), (tempfile.gettempdir(), 'TEMP'), (home, 'HOME')):
        for p in sorted({str(path), str(Path(path).resolve())} if path else (), key=len, reverse=True):
            parts = [re.escape(x) for x in re.split(r'[\\/]+', p)]
            if len(list(filter(None, parts))) < 2: continue                 # a whole drive
            text = re.sub(r'[\\/]+'.join(parts) + r'(?![^\s\\/:"\'),;])', lambda m: f'<{name}>', text, flags=re.I)
    text = re.sub(r'(?i)((?:[a-z]:[\\/]+(?:users|documents and settings)|/users|/home)[\\/]+)[^\\/:*?"<>|\n]+', r'\1<USER>', text)
    text = re.sub(r'(?i)(OneDrive) - [^\\/:*?"<>|\n]+', r'\1', text)
    names = {home.name: 'USER', **{os.environ.get(k, ''): v for k, v in (('USERNAME', 'USER'), ('USER', 'USER'), ('USERDOMAIN', 'PC'), ('COMPUTERNAME', 'PC'))}, platform.node(): 'PC'}
    for n, name in sorted(names.items(), key=lambda x: -len(x[0])):
        if len(n) > 2: text = re.sub(rf'(?i)(?<![\w<]){re.escape(n)}(?!\w)', f'<{name}>', text)
    return text


# ---- the command line

OWN = Work(ROOT, TOOLS / 'staging')            # setup.sh works in the repository

def show(part, text, last=['', -1]):
    if (text, int(part * 100)) != (last[0], last[1]): print(f'{int(part * 100):3} %  {text}', flush=True)
    last[:] = text, int(part * 100)


def main():
    if sys.argv[1:2] == ['--step']: return run_tool(sys.argv[2:])
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, usage=argparse.SUPPRESS)
    p.add_argument('game', nargs='?'); p.add_argument('target', nargs='?')
    p.add_argument('--check', action='store_true'); p.add_argument('--data', action='store_true'); p.add_argument('--install', metavar='TARGET'); p.add_argument('--farm', nargs=2)
    p.add_argument('--program', type=Path, default=ROOT); p.add_argument('--jobs', type=int, default=0)
    a = p.parse_args()
    if a.install:
        target = target_of(a.install)
        return install(a.program, target, None if up_to_date(target) else OWN, show, lambda: False)
    if a.farm:
        f = farm(a.farm[0], target_of(a.farm[1]))
        return print(farm_is(f), farm_finished(f), *(['Not transferred:'] * bool(f['lost']) + ['  ' + l for l in f['lost']]), sep='\n')
    if not a.game: raise Problem('Give the folder of Stardew Valley.')
    content = content_of(a.game)
    if a.check or a.data:
        check_game(content)
        print(f'Stardew Valley {check_version.VERSION}: all files are correct ({content})')
        if a.data: convert_data(content, OWN, show, lambda: False, a.jobs or os.cpu_count() or 1)
        return
    if not a.target: raise Problem('Give a folder for the result.')
    target = target_of(a.target)
    print(f'Game:   {content}\nTarget: {target}')
    print(finished(target, convert(content, target, a.program, show, jobs=a.jobs)))


if __name__ == '__main__':
    try: main()
    except Problem as e: sys.exit(f'ERROR: {e}')
    except KeyboardInterrupt: sys.exit('Stopped.')
