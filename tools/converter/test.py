#!/usr/bin/env python3
"""test.py: tests of tools/convert.py that need no game files.   python3 tools/converter/test.py"""
import json, os, re, struct, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app, convert
from convert import Problem, Stopped

PBP = b'\0PBP' + struct.pack('<9I', 0x10000, 40, 44, 44, 44, 44, 44, 44, 48) + b'SFO!' + b'PSP!'


class Tests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = Path(d.name).resolve()

    def make(self, *names):
        for n in names:
            p = self.d / n
            p.parent.mkdir(parents=True, exist_ok=True)
            if n.endswith('/'): p.mkdir(exist_ok=True)
            else: p.write_bytes(b'x')
        return self.d

    def game(self, at='Stardew Valley/Content'):
        self.make(f'{at}/XACT/', f'{at}/Data/')
        return self.d / at

    def says(self, text, f, *a):
        with self.assertRaises(Problem) as e: f(*a)
        self.assertIn(text, str(e.exception))

    def test_game_folder(self):
        c = self.game()
        self.make('Stardew Valley/Stardew Valley.exe')
        for p in ('Stardew Valley', 'Stardew Valley/Content', 'Stardew Valley/Content/Data', 'Stardew Valley/Stardew Valley.exe', ''): self.assertEqual(convert.content_of(self.d / p), c)
        self.says('does not exist', convert.content_of, self.d / 'no')
        with tempfile.TemporaryDirectory() as e: self.says('not the folder of Stardew Valley', convert.content_of, e)

    def test_mac_and_gog_folders(self):
        c = self.game('Stardew Valley.app/Contents/Resources/Content')
        for p in ('Stardew Valley.app', ''): self.assertEqual(convert.content_of(self.d / p), c)
        c = self.game('gog/game/Content')
        self.assertEqual(convert.content_of(self.d / 'gog'), c)

    def test_long_paths_can_wrap(self):
        path = 'D:\\Games\\Converted\\' + 'x' * 60 + '/a_b'
        text = app.breakable(f'The folder {path} contains other files.')
        self.assertEqual(text.replace('\u200b', ''), f'The folder {path} contains other files.')
        self.assertLessEqual(max(map(len, re.split('[ \u200b]', text))), 25)

    def test_a_farm_of_the_pc(self):
        """read alone, converted, converted again to the same name, and not into the PC game's own folder"""
        sys.path.append(str(convert.TOOLS / 'pcsave'))
        import sample
        save = self.d / 'Ann_123456789'
        save.mkdir()
        self.says('There is no saved farm in Ann_123456789', convert.farm, save)
        (save / save.name).write_bytes(sample.some())
        self.assertEqual(convert.farm_is(convert.farm(save)), 'Ann, Hill Farm, year 3, fall 12, 500 g')
        target = convert.target_of(self.d / 'out')
        for _ in range(2): f = convert.farm(save, target)
        self.assertEqual([p.name for p in target.iterdir()], [Path(f['file']).name])
        self.assertRegex(convert.farm_finished(f), r'Copy Hill_\d+\.farm from')
        c = self.game()
        convert.check_target(target, c)                          # the game can still be converted to this folder
        self.says('Your copy of Stardew Valley', convert.farm, save, c.parent)
        (save / save.name).write_bytes(sample.save(gameVersion='1.5.6'))
        self.says('saved by version 1.5.6', convert.farm, save)

    def test_wrong_files(self):
        c = self.game()
        self.says('not from version 1.6.15', convert.check_game, c)
        (c.parent / 'Stardew Valley.deps.json').write_text('{"Stardew Valley/1.6.8.24119": {}}')
        self.says('This is Stardew Valley 1.6.8.24119', convert.check_game, c)
        (c.parent / 'Stardew Valley.deps.json').write_text('{"Stardew Valley/1.6.15.24356": {}}')
        self.says('game files are missing', convert.check_game, c)
        with mock.patch('check_version.main', lambda *a: ['changed: Portraits/Abigail.xnb']): self.says('1 game files are different from the original, for example Portraits/Abigail.xnb', convert.check_game, c)
        with self.assertRaises(Stopped): convert.check_game(c, stop=lambda: True)

    def test_target(self):
        for p in ('games', 'games/Stardew Valley'): self.assertEqual(convert.target_of(self.d / p), self.d / 'games/Stardew Valley')

    def test_target_problems(self):
        c = self.game()
        self.make('full/Stardew Valley/photo.jpg', 'old/Stardew Valley/EBOOT.PBP', 'file')
        with mock.patch.object(convert, 'GAME_ROOM', 0): convert.check_target(self.d / 'old/Stardew Valley', c); convert.check_target(self.d / 'new/Stardew Valley', c)
        self.says('contains other files', convert.check_target, self.d / 'full/Stardew Valley', c)
        self.says('inside your copy', convert.check_target, c.parent / 'Mods', c)
        self.says('is in this folder', convert.check_target, convert.target_of(c.parent.parent), c)
        self.says('is a file', convert.check_target, self.d / 'file/Stardew Valley', c)
        with mock.patch.object(convert, 'GAME_ROOM', 1 << 60): self.says('not enough free space', convert.check_target, self.d / 'new/Stardew Valley', c)
        if os.name == 'posix' and os.geteuid():
            (self.d / 'locked').mkdir(mode=0o500)
            self.says('not possible to write', convert.check_target, self.d / 'locked/Stardew Valley', c)

    def test_reports_have_no_names(self):
        home = Path.home()
        with mock.patch.dict(os.environ, {'USERNAME': 'JaneDoe', 'COMPUTERNAME': 'JANES-LAPTOP'}):
            text = convert.private('File "D:\\\\Jane\\\\Games\\\\Stardew Valley\\Content\\x.xnb"\n'
                                   'D:/Out of Jane/Stardew Valley/EBOOT.PBP\n'
                                   'C:\\' 'Users\\JANE-D~1\\AppData\\Local\\Temp\\sdwv-1\\staging\n'
                                   'C:\\' 'Users\\Jane Doe\\OneDrive - Her Company\\a.txt, /home' '/jane/b, /Users' '/jane doe/c\n'
                                   f'{home / "d"} \\\\JANES-LAPTOP\\share janedoe\npack ru: exit code 1', 'D:\\Jane\\Games\\Stardew Valley', 'D:/Out of Jane')
        self.assertNotRegex(text.lower(), 'jane|her company')
        self.assertNotIn(str(home), text)
        for part in '<GAME>', 'Content\\x.xnb', '<RESULT>/Stardew Valley/EBOOT.PBP', 'sdwv-1\\staging', 'a.txt', 'pack ru: exit code 1': self.assertIn(part, text)

    def test_icon(self):
        b = convert.with_icon(PBP, b'PNG')
        at = struct.unpack_from('<8I', b, 8)
        self.assertEqual((b[at[0]:at[1]], b[at[1]:at[2]], b[at[6]:at[7]]), (b'SFO!', b'PNG', b'PSP!'))
        with self.assertRaises(RuntimeError): convert.with_icon(b, b'PNG')

    def installed(self):
        w = convert.Work(self.d / 'work')
        self.make('work/assets/music/00001.adp', 'work/staging/', 'program/vram4.prx', 'games/Stardew Valley/sdwv.opt', 'games/Stardew Valley/assets/music/99999.adp')
        w.pak.write_bytes(b'SPK1')
        w.icon.write_bytes(b'PNG')
        (self.d / 'program/EBOOT.PBP').write_bytes(PBP)
        t = self.d / 'games/Stardew Valley'
        convert.install(self.d / 'program', t, w, lambda p, s: None, lambda: False)
        return t

    def test_install(self):
        t = self.installed()
        names = sorted(p.relative_to(t).as_posix() for p in t.rglob('*') if p.is_file())
        self.assertEqual(names, ['EBOOT.PBP', 'assets.pak', 'assets/music/00001.adp', 'converted.json', 'icon0.png', 'sdwv.opt', 'vram4.prx'])
        self.assertTrue(convert.up_to_date(t))

    def test_new_program_only(self):
        t = self.installed()
        (self.d / 'program/vram4.prx').write_bytes(b'new')
        with mock.patch.object(convert, 'run', side_effect=AssertionError), mock.patch.object(convert, 'GAME_ROOM', 0):
            self.assertTrue(convert.convert(self.game(), t, self.d / 'program', lambda p, s: None))
        self.assertEqual((t / 'vram4.prx').read_bytes(), b'new')
        self.assertIn(b'PNG', (t / 'EBOOT.PBP').read_bytes())
        (t / 'assets.pak').write_bytes(b'damaged')
        self.assertIsNone(convert.up_to_date(t))

    def test_stop_keeps_the_old_file(self):
        (self.d / 'a').write_bytes(b'old')
        with self.assertRaises(Stopped): convert.put(b'new', self.d / 'a', lambda n: None, lambda: True)
        self.assertEqual([(p.name, p.read_bytes()) for p in self.d.iterdir()], [('a', b'old')])

    def test_a_scanner_holds_the_new_file(self):
        real, calls = os.replace, []

        def replace(a, b):
            calls.append(a)
            if len(calls) < 3: raise PermissionError(13, 'in use')
            real(a, b)
        with mock.patch('os.replace', replace): convert.put(b'new', self.d / 'a', lambda n: None, lambda: False)
        self.assertEqual((self.d / 'a').read_bytes(), b'new')

    def test_steps(self):
        log = self.d
        tool = lambda c: [sys.executable, '-c', c[0]]
        step = lambda name, code, *after: convert.Step(name, name, 1, [code], after)
        with mock.patch.object(convert, 'tool', tool):
            a = str(self.d / 'a.txt')
            convert.run([step('2', f'open({a!r}, "a").write("2")', '1'), step('1', f'open({a!r}, "a").write("1")')], log, lambda p, s: None, lambda: False, 4)
            self.assertEqual((self.d / 'a.txt').read_text(), '12')
            with self.assertRaisesRegex(RuntimeError, 'exit code 1.*(.|\n)*went wrong'): convert.run([step('x', 'raise SystemExit("went wrong")')], log, lambda p, s: None, lambda: False, 1)
            long = [step('l', 'import time; time.sleep(60)')]
            with self.assertRaises(Stopped): convert.run(long, log, lambda p, s: None, lambda: long[0].process is not None, 1)
            self.assertIsNotNone(long[0].process.returncode)

    def test_all_steps_can_run(self):
        todo = convert.steps(self.d, self.d, self.d, self.d)
        names = {s.name for s in todo}
        self.assertEqual(len(names), len(todo))
        for s in todo:
            self.assertTrue(names.issuperset(s.after), s)
            self.assertTrue((convert.TOOLS / s.command[0]).is_file(), s)


if __name__ == '__main__': unittest.main()
