#!/usr/bin/env python3
"""The converter app: a window for tools/convert.py.

  python3 tools/converter/app.py                        the window
  python3 tools/converter/app.py --pictures FOLDER      saves a picture of each state of the window
  python3 tools/converter/app.py --selftest FOLDER      the same pictures, and checks that the package is complete
Any other arguments go to convert.py, so the app is also the command line tool."""
import re, subprocess, sys, threading, time, traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import convert, field, icon

PROGRAM = HERE / 'program' if convert.APP else convert.ROOT
TITLE = 'Stardew Valley PSP Converter'
VERSION = (HERE / 'VERSION').read_text(encoding='utf-8').strip()


def breakable(text):
    """places (of no width) where a line may end: in a path of Windows Qt finds none, and the text would go on beyond the window"""
    return re.sub(r'[\\/_](?=\S)|[^\s\\/_]{24}(?=[^\s\\/_])', lambda m: m[0] + '\u200b', text)


def window(pictures=None):
    from PySide6.QtCore import QObject, QSettings, Qt, QTimer, QUrl, Signal
    from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
    from PySide6.QtWidgets import (QApplication, QBoxLayout, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget)

    season = field.SEASONS[(time.localtime().tm_mon // 3 - 1) % 4]      # March to May is spring
    #            paper, ink, soft ink, the main colour, its shadow, lines, cards
    COLOURS = {'spring': ('#e6f1d6', '#22331b', '#50663f', '#a8386f', '#6b2347', '#bfd5a5', '#f7fbef'),
               'summer': ('#fdf3cd', '#33290f', '#6b5a2b', '#2c7a3f', '#1b4d27', '#e2cf8e', '#fffaf0'),
               'fall': ('#f8dfc2', '#3b1f10', '#7b4a2b', '#a3391c', '#672411', '#e5b98d', '#fff4e6'),
               'winter': ('#dfeaf6', '#17263c', '#46607f', '#2a5fa5', '#1a3c69', '#b6cbe2', '#f5f9fe')}

    def style(season):
        paper, ink, soft, main, shadow, line, card = COLOURS[season]
        return f'''
        QWidget {{ background: {paper}; color: {ink}; font-size: 14px; }}
        QLabel {{ background: transparent; }}
        QLabel#sub, QLabel#small {{ color: {soft}; }}
        QLabel#small {{ font-size: 12px; }}
        QFrame#card {{ background: {card}; border: 2px solid {line}; border-radius: 12px; }}
        QFrame#card[drag="true"] {{ border: 2px dashed {main}; }}
        QLabel#head {{ font-family: "{FONT}"; font-size: 21px; }}
        QLabel#path {{ background: {paper}; border: 1px solid {line}; border-radius: 6px; padding: 7px 9px; }}
        QLabel#state[kind="ok"] {{ color: #23703a; font-weight: 600; }} QLabel#state[kind="bad"] {{ color: #b3261e; font-weight: 600; }} QLabel#state[kind="wait"] {{ color: {soft}; }}
        QPushButton {{ background: {card}; border: 2px solid {line}; border-radius: 8px; padding: 6px 15px; min-height: 18px; font-weight: 600; }}
        QPushButton:hover {{ background: {paper}; }} QPushButton:focus {{ border-color: {main}; }} QPushButton:disabled {{ color: {line}; }}
        QPushButton#go {{ font-family: "{FONT}"; font-size: 22px; font-weight: 400; color: white; background: {main}; border: 0; border-bottom: 4px solid {shadow}; border-radius: 10px; padding: 9px 30px; min-height: 24px; }}
        QPushButton#go:hover {{ border-bottom-width: 3px; margin-top: 1px; }} QPushButton#go:pressed {{ border-bottom-width: 0; margin-top: 4px; }}
        QPushButton#more {{ background: transparent; border: 0; color: {soft}; text-align: left; padding: 4px 2px; }} QPushButton#more:hover, QPushButton#more:focus {{ color: {main}; }}
        QPushButton#go:focus {{ border-bottom-color: {ink}; }} QPushButton#go:disabled {{ background: {line}; border-bottom-color: {line}; color: {card}; }}
        QLabel#percent {{ font-size: 24px; font-weight: 700; color: {main}; }}
        QScrollBar:vertical {{ background: {paper}; width: 12px; }} QScrollBar::handle:vertical {{ background: {line}; border-radius: 6px; min-height: 30px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QMessageBox QPushButton {{ min-width: 70px; }}'''

    class Bridge(QObject):                     # what the worker threads tell the window
        checked = Signal(int, str, str)
        progress = Signal(float, str)
        ended = Signal(str, str)
        farm_read = Signal(int, object, str, str)

    class Farm(QWidget):
        """the farm at the top, which grows with the work (field.py), and the title in its sky"""
        def __init__(self):
            super().__init__()
            self.season, self.state, self.part, self.shown, self.now = season, 0, 0.0, 0.0, 0.0
            self.setAccessibleName('Stardew Valley for PSP')
            self.timer = QTimer(self, interval=100)
            self.timer.timeout.connect(self.step)

        def showEvent(self, e): self.timer.start()

        def hideEvent(self, e): self.timer.stop()

        def step(self):
            self.now += .1
            self.shown += (self.part - self.shown) * .12       # the work goes in jumps, the plants don't
            self.update()

        def paintEvent(self, e):
            p = QPainter(self)
            way = QPainterPath()
            way.addRoundedRect(self.rect(), 14, 14)
            p.setRenderHint(QPainter.Antialiasing)
            p.setClipPath(way)
            im = field.draw(self.season, self.state, self.shown, self.now)
            p.drawImage(self.rect(), QImage(im.tobytes(), field.W, field.H, field.W * 3, QImage.Format_RGB888))
            f = QFont(FONT)
            f.setPixelSize(36)
            f.setLetterSpacing(QFont.AbsoluteSpacing, 3)
            p.scale(self.width() / (4 * field.W), self.width() / (4 * field.W))
            title = QPainterPath()
            title.addText(22, 50, f, 'Stardew Valley for PSP')
            p.strokePath(title, QPen(QColor('#1d2b3a'), 8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.fillPath(title, QColor('#fff6d8'))

    class Bar(QWidget):
        """how much is done, in dots of 4 like the farm. A light runs over it, so that one sees that it works"""
        def __init__(self, farm):
            super().__init__()
            self.farm = farm                   # which has the season, the clock and the smooth value
            self.setFixedHeight(32)
            farm.timer.timeout.connect(self.update)

        def paintEvent(self, e):
            p, dot = QPainter(self), 4
            w, h = self.width() // dot, self.height() // dot
            _, ink, _, main, shadow, line, _ = map(QColor, COLOURS[self.farm.season])
            box = lambda x, y, a, b, c: p.fillRect(x * dot, y * dot, a * dot, b * dot, c)
            box(1, 0, w - 2, h, ink); box(0, 1, w, h - 2, ink)                      # the frame, without its corners
            box(1, 1, w - 2, h - 2, line)
            box(1, 1, w - 2, 1, line.darker(118))
            done = round((w - 2) * self.farm.shown)
            if not done: return
            box(1, 1, done, h - 2, main)
            box(1, 1, done, 1, main.lighter(150)); box(1, h - 2, done, 1, shadow)
            at = int(self.farm.now * 40) % (w + 60) - 20
            for k in range(1, h - 1):
                a, b = max(1, at - k), min(done + 1, at - k + 7)
                if a < b: box(a, k, b - a, 1, main.lighter(125 if 1 < k < h - 2 else 165))
            if done < w - 2: box(done, 1, 1, h - 2, main.lighter(175))                 # its front

    class PathLabel(QLabel):
        """a path on one line, with its middle left out if it is too long"""
        def show_path(self, path):
            self.path = path
            self.setToolTip(path)
            self.resizeEvent()

        def resizeEvent(self, e=None): self.setText(self.fontMetrics().elidedText(getattr(self, 'path', self.text()), Qt.ElideMiddle, max(60, self.contentsRect().width() - 22)))

    class Card(QFrame):
        """one step: a head, a line of help, its fields. Takes a folder that is dropped on it"""
        def __init__(self, number, head, text, dropped):
            super().__init__(objectName='card')
            self.setAcceptDrops(True)
            self.dropped, self.box = dropped, QVBoxLayout(self)
            self.box.setContentsMargins(18, 12, 18, 14)
            self.box.setSpacing(8)
            self.box.addWidget(QLabel(f'{number}  {head}'.strip(), objectName='head'))
            t = QLabel(text, objectName='sub')
            t.setWordWrap(True)
            self.box.addWidget(t)
            self.state = QLabel(objectName='state')
            self.state.setWordWrap(True)
            self.state.setTextInteractionFlags(Qt.TextSelectableByMouse)

        def say(self, kind, text):
            self.state.setVisible(bool(text))
            self.state.setProperty('kind', kind)
            self.state.setText({'ok': '\u2713  ', 'bad': '\u2717  ', 'wait': '\u2026  '}.get(kind, '') + breakable(text))
            self.state.style().polish(self.state)
            QTimer.singleShot(0, self.window().fit)

        def mark(self, on):
            self.setProperty('drag', on)
            self.style().polish(self)

        def dragEnterEvent(self, e):
            if e.mimeData().hasUrls() and self.isEnabled(): e.acceptProposedAction(); self.mark(True)

        def dragLeaveEvent(self, e): self.mark(False)

        def dropEvent(self, e):
            self.mark(False)
            if e.mimeData().urls(): self.dropped(e.mimeData().urls()[0].toLocalFile())

    class Window(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowTitle(TITLE)
            self.content, self.target, self.turn, self.stop, self.worker = None, None, 0, threading.Event(), None
            self.settings, self.folder = QSettings('stardew-valley-psp', 'converter'), None
            self.say = Bridge()
            self.say.checked.connect(self.game_checked)
            self.say.progress.connect(self.show_progress)
            self.say.ended.connect(self.ended)
            self.say.farm_read.connect(self.farm_read)
            self.page, self.view, self.high = QWidget(), QScrollArea(self), 0      # what doesn't fit on the screen can be scrolled to
            self.page.setMaximumWidth(1000)
            self.view.setWidget(self.page)
            self.view.setWidgetResizable(True)
            self.view.setAlignment(Qt.AlignHCenter)
            self.view.setFrameShape(QFrame.NoFrame)
            self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            around = QVBoxLayout(self)
            around.setContentsMargins(0, 0, 0, 0)
            around.addWidget(self.view)
            box = QVBoxLayout(self.page)
            box.setContentsMargins(24, 24, 24, 16)
            box.setSpacing(14)
            self.farm = Farm()
            box.addWidget(self.farm)
            t = QLabel('Makes the PSP game from your own copy of Stardew Valley 1.6.15. Your copy is not changed.', objectName='sub')
            t.setWordWrap(True)
            box.addWidget(t)

            self.game = g = Card(1, 'Your copy of Stardew Valley', 'Select its folder, or drop it here. In Steam: right-click the game, then Manage > Browse local files.', self.pick_game)
            row = QHBoxLayout()
            self.path = PathLabel(objectName='path')
            self.path.setMinimumWidth(120)
            self.path.show_path('Not selected')
            b = QPushButton('Browse\u2026')
            b.clicked.connect(self.browse_game)
            row.addWidget(self.path, 1); row.addWidget(b)
            g.box.addLayout(row); g.box.addWidget(g.state); g.box.addStretch()

            self.place = p = Card(2, 'Where to save the game', 'Select any folder on this computer. You copy the game to the PSP later.', self.pick_folder)
            row = QHBoxLayout()
            self.place_path = PathLabel(objectName='path')
            self.place_path.setMinimumWidth(120)
            self.place_path.show_path('Not selected')
            b = QPushButton('Browse\u2026')
            b.clicked.connect(self.browse_folder)
            row.addWidget(self.place_path, 1); row.addWidget(b)
            p.box.addLayout(row); p.box.addWidget(p.state); p.box.addStretch()
            self.folders = QBoxLayout(QBoxLayout.LeftToRight)
            self.folders.setSpacing(14)
            self.folders.addWidget(g, 1); self.folders.addWidget(p, 1)
            box.addLayout(self.folders)

            self.last = Card(3, 'Convert', 'This takes a few minutes. You can use the computer for other things.', lambda f: None)
            self.last.setAcceptDrops(False)
            row = QHBoxLayout()
            self.go, self.cancel, self.open = QPushButton('Convert', objectName='go'), QPushButton('Cancel'), QPushButton('Open the folder')
            self.details = QPushButton('Show details')
            self.go.clicked.connect(self.start); self.cancel.clicked.connect(self.ask_cancel)
            self.open.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.target.parent))))
            self.details.clicked.connect(self.show_details)
            for w in (self.go, self.cancel, self.open, self.details): row.addWidget(w)
            row.addStretch()
            self.percent, self.doing, self.left = QLabel(objectName='percent'), QLabel(), QLabel(objectName='sub')
            self.percent.setMinimumWidth(78)
            self.percent.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            bar, under = QHBoxLayout(), QHBoxLayout()
            bar.setSpacing(12)
            bar.addWidget(Bar(self.farm), 1); bar.addWidget(self.percent)
            self.doing.setWordWrap(True)
            under.addWidget(self.doing, 1); under.addWidget(self.left)
            self.work = QWidget()
            self.work.setStyleSheet('background: transparent')
            inside = QVBoxLayout(self.work)
            inside.setContentsMargins(0, 2, 0, 2)
            inside.setSpacing(6)
            inside.addLayout(bar); inside.addLayout(under)
            self.last.box.addWidget(self.work); self.last.box.addWidget(self.last.state); self.last.box.addLayout(row)
            box.addWidget(self.last)

            self.more = QPushButton(objectName='more')
            self.more.clicked.connect(lambda: self.show_farm(self.save.isHidden()))
            box.addWidget(self.more, 0, Qt.AlignLeft)
            self.save = s = Card('', 'A farm from your PC', 'Select the folder of one saved farm, or drop it here. The PSP game adds it as a new farm. Your save on the PC is not changed.', self.pick_save)
            row = QHBoxLayout()
            self.save_path = PathLabel(objectName='path')
            self.save_path.setMinimumWidth(120)
            self.save_path.show_path('Not selected')
            b = QPushButton('Browse\u2026')
            b.clicked.connect(self.browse_save)
            row.addWidget(self.save_path, 1); row.addWidget(b)
            s.box.addLayout(row); s.box.addWidget(s.state)
            row = QHBoxLayout()
            self.bring, self.farm_open, self.missing = QPushButton('Convert farm'), QPushButton('Open folder'), QPushButton('Show list')
            self.bring.clicked.connect(self.bring_farm); self.missing.clicked.connect(self.show_missing)
            self.farm_open.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(convert.target_of(self.folder)))))
            for w in (self.bring, self.farm_open, self.missing): row.addWidget(w)
            row.addStretch()
            s.box.addLayout(row)
            box.addWidget(s)
            self.saved, self.reading = None, 0                    # the folder of the farm; the number of the last reading
            self.show_farm(False)
            box.addStretch()
            foot = QLabel(f'Version {VERSION}. Unofficial fan project, not made or supported by ConcernedApe. It contains no game files.', objectName='small')
            foot.setWordWrap(True)
            box.addWidget(foot)
            for w in (self.work, self.last.state, self.cancel, self.open, self.details, self.farm_open, self.missing): w.hide()
            self.setMinimumSize(480, 320)
            self.resize(880, 600)

        def arrange(self):
            """the two folders side by side or one below the other, and the page as tall as its texts need. -> the height that needs no scroll bar"""
            for x in self.game.box, self.place.box, self.last.box, self.save.box, self.folders, self.page.layout(): x.invalidate()       # else Qt answers with the height of the text before
            for bar in 0, 12:                  # the width without a scroll bar, then with one, if the height is too small
                wide = min(self.width() - bar, self.page.maximumWidth())
                self.folders.setDirection(QBoxLayout.LeftToRight if wide >= 720 else QBoxLayout.TopToBottom)
                self.farm.setFixedHeight(round((wide - 48) * field.H / field.W))       # always the same shape
                need = self.page.layout().totalHeightForWidth(wide)
                if not bar: whole = need
                if need <= self.height(): break
            self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn if bar else Qt.ScrollBarAlwaysOff)
            self.page.setMinimumHeight(need)
            return whole

        def fit(self):
            """a taller window for more text, as far as the screen goes, unless the user chose the size"""
            need = self.arrange()
            if self.isMaximized() or self.isFullScreen() or self.high not in (0, self.height()): return
            self.high = min(need, self.screen().availableGeometry().height() - 60)
            self.resize(self.width(), self.high)

        def resizeEvent(self, e): self.arrange()

        def begin(self):
            old = self.settings.value('game', '')
            if old and Path(old).is_dir(): self.pick_game(old)
            else: self.game.say('wait', 'Select a folder')
            old = self.settings.value('folder', '')
            if old and Path(old).is_dir(): self.pick_folder(old)
            else: self.place_changed()

        # ---- step 1
        def browse_game(self):
            if d := QFileDialog.getExistingDirectory(self, 'Select the folder of Stardew Valley', str(self.content or Path.home())): self.pick_game(d)

        def pick_game(self, path):
            self.turn += 1                     # an earlier check is no longer of interest
            self.content = None
            self.path.show_path(str(path))
            try: content = convert.content_of(path)
            except convert.Problem as e: self.game.say('bad', str(e)); return self.ready()
            self.game.say('wait', 'Checking the game files')
            self.ready()

            def work(turn=self.turn):
                try: convert.check_game(content, stop=lambda: turn != self.turn); self.say.checked.emit(turn, str(content), '')
                except convert.Stopped: pass
                except Exception as e: self.say.checked.emit(turn, str(content), str(e) or repr(e))
            threading.Thread(target=work, daemon=True).start()

        def game_checked(self, turn, content, problem):
            if turn != self.turn: return
            if problem: self.game.say('bad', problem)
            else:
                self.content = Path(content)
                self.settings.setValue('game', content)
                self.game.say('ok', 'Stardew Valley 1.6.15, all files are correct')
            self.place_changed()

        # ---- step 2
        def browse_folder(self):
            if d := QFileDialog.getExistingDirectory(self, 'Select a folder for the game', str(self.folder or Path.home())): self.pick_folder(d)

        def pick_folder(self, path):
            self.folder = Path(path)
            self.place_path.show_path(str(self.folder))
            self.place_changed()

        def place_changed(self):
            self.target = None
            if not self.folder: self.place.say('wait', 'Select a folder')
            else:
                target = convert.target_of(self.folder)
                try:
                    if self.content: convert.check_target(target, self.content)
                    self.target = target
                    self.place.say('ok', f'The game goes to {target}' + (', where it replaces the older version' if (target / 'EBOOT.PBP').is_file() else ''))
                except (convert.Problem, OSError) as e: self.place.say('bad', str(e))
            self.ready()

        # ---- step 3
        def ready(self):
            if self.worker: return
            self.go.setEnabled(bool(self.content and self.target))
            self.farm.state = bool(self.content) + bool(self.target)

        def busy(self, on):
            for w in (self.game, self.place, self.save): w.setEnabled(not on)
            self.go.setVisible(not on); self.cancel.setVisible(on); self.work.setVisible(on); self.last.state.setVisible(not on)
            if on: self.open.hide(); self.details.hide(); self.farm.state = 3; self.farm.shown = 0

        def start(self):
            self.stop.clear()
            self.settings.setValue('folder', str(self.folder))
            self.busy(True)
            self.began = time.monotonic()
            self.left.setText('')
            self.show_progress(0, 'Starting')

            def work(content=self.content, target=self.target, folder=self.folder):
                def private(text): return convert.private(text, content.parent, folder)
                try:
                    self.say.ended.emit('ok', convert.finished(target, convert.convert(content, target, PROGRAM, self.say.progress.emit, self.stop.is_set)))
                except convert.Stopped: self.say.ended.emit('wait', 'The conversion was cancelled.')
                except convert.Problem as e: self.say.ended.emit('bad', str(e))
                except OSError as e: self.say.ended.emit('bad', private(f'It was not possible to read or write a file: {e}'))
                except Exception: self.say.ended.emit('error', private(traceback.format_exc()))
            self.worker = threading.Thread(target=work, daemon=True)
            self.worker.start()

        def show_progress(self, part, text):
            self.farm.part = part
            self.percent.setText(f'{int(part * 100)} %')
            self.doing.setText(text)
            spent = time.monotonic() - self.began
            if part > .12 and spent > 15:      # before that it would only be a guess
                minutes = round(spent / part * (1 - part) / 60)
                self.left.setText(f'About {minutes} minute{"s" * (minutes > 1)} left' if minutes else 'Less than a minute left')

        def ask_cancel(self):
            if QMessageBox.question(self, TITLE, 'Cancel the conversion?') == QMessageBox.Yes:
                self.stop.set()
                self.cancel.setEnabled(False)
                self.doing.setText('Cancelling')

        def ended(self, kind, text):
            self.worker = None
            self.cancel.setEnabled(True)
            self.busy(False)
            self.trouble = text if kind == 'error' else ''
            self.details.setVisible(kind == 'error')
            self.last.say('bad' if kind == 'error' else kind, 'The conversion failed. Nothing in your copy of the game was changed. Please report the details.' if kind == 'error' else text)
            self.open.setVisible(kind == 'ok')
            self.go.setText('Convert again' if kind == 'ok' else 'Convert')
            self.ready()
            if kind == 'ok': self.farm.state = 4
            elif kind != 'wait': self.farm.state = -1

        # ---- the optional one: a farm of the PC
        def show_farm(self, on):
            self.save.setVisible(on)
            self.more.setText(('\u25be' if on else '\u25b8') + '  Optional: bring a farm from your PC')
            self.bring.setEnabled(bool(self.saved))
            if on and not self.saved and not self.save.state.text(): self.save.say('wait', 'Select a farm')
            QTimer.singleShot(0, self.fit)
            self.look_at_farm()

        def look_at_farm(self):
            """on a low screen: down to it, once the page has its new height"""
            QTimer.singleShot(50, lambda: self.save.isHidden() or self.view.ensureWidgetVisible(self.save, 0, 10))

        def browse_save(self):
            if d := QFileDialog.getExistingDirectory(self, 'Select the folder of one saved farm', str(Path(self.saved).parent if self.saved else convert.saves_folder())): self.pick_save(d)

        def pick_save(self, path):
            self.saved = None
            self.save_path.show_path(str(path))
            self.save.say('wait', 'Reading the farm')
            self.read_farm(path)

        def bring_farm(self):
            if not self.folder: self.browse_folder()
            if not self.folder: return
            self.save.say('wait', 'Converting the farm')
            self.read_farm(self.saved, convert.target_of(self.folder))

        def read_farm(self, path, target=None):
            self.reading += 1
            self.bring.setEnabled(False)
            self.farm_open.hide(); self.missing.hide()

            def work(turn=self.reading):
                found, problem, details = None, '', ''
                try: found = convert.farm(path, target)
                except convert.Problem as e: problem = str(e)
                except OSError as e: problem = convert.private(f'It was not possible to read or write a file: {e}', None, self.folder)
                except Exception: problem, details = 'This farm could not be converted. Please report the details.', convert.private(traceback.format_exc(), path, self.folder)
                self.say.farm_read.emit(turn, found and {**found, 'path': str(path)}, problem, details)
            threading.Thread(target=work, daemon=True).start()

        def farm_read(self, turn, found, problem, details):
            if turn != self.reading: return
            if found: self.saved = found['path']
            self.bring.setEnabled(bool(self.saved))
            self.lost = found['lost'] if found else []
            self.farm_trouble = details
            self.missing.setText('Show details' if details else 'Show list')
            self.missing.setVisible(bool(details or self.lost))
            if problem: self.save.say('bad', problem)
            elif 'file' not in found: self.save.say('ok', convert.farm_is(found))
            else:
                n = len(self.lost)
                self.save.say('ok', convert.farm_finished(found) + (f'\n{n} thing{"s" * (n > 1)} could not come along.' if n else ''))
                self.farm_open.show()
            self.look_at_farm()

        def show_missing(self):
            if self.farm_trouble: self.trouble = self.farm_trouble; return self.show_details()
            m = QMessageBox(QMessageBox.Information, TITLE, 'These could not come along. The PSP game does not have them, or has no place for them.', QMessageBox.Close, self)
            m.setInformativeText('\n'.join(self.lost[:12]) + (f'\nand {len(self.lost) - 12} more' if len(self.lost) > 12 else ''))
            if len(self.lost) > 12: m.setDetailedText('\n'.join(self.lost))
            m.exec()

        def show_details(self):
            m = QMessageBox(QMessageBox.Critical, TITLE, 'Details of the problem. Copy this text into your report.', QMessageBox.Close, self)
            m.setDetailedText(f'{TITLE} {VERSION}, {sys.platform}\n{self.trouble}')
            m.setInformativeText(self.trouble.strip().splitlines()[-1][:300])
            copy = m.addButton('Copy', QMessageBox.ActionRole)
            m.exec()
            if m.clickedButton() is copy: QApplication.clipboard().setText(m.detailedText())

        def closeEvent(self, e):
            if self.worker:
                if QMessageBox.question(self, TITLE, 'A conversion is running. Stop it and close?') != QMessageBox.Yes: return e.ignore()
                self.stop.set()
                self.worker.join(15)
            self.turn += 1
            e.accept()

    app = QApplication(sys.argv[:1])
    FONT = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(str(HERE / 'pixelify.ttf')))[0]
    app.setApplicationName(TITLE)
    app.setStyle('Fusion')
    app.setStyleSheet(style(season))
    app.setWindowIcon(QIcon(QPixmap.fromImage(QImage(icon.draw(256).tobytes(), 256, 256, QImage.Format_RGBA8888))))
    w = Window()
    if pictures: return states(app, w, Path(pictures), lambda s: (app.setStyleSheet(style(s)), setattr(w.farm, 'season', s)))
    w.show()
    QTimer.singleShot(0, w.begin)
    return app.exec()


def states(app, w, out, dress):
    """a picture of each state of the window, with made-up folders"""
    out.mkdir(parents=True, exist_ok=True)
    w.farm.now = 3

    def take(name, part=0.0, size=(880, 0)):
        w.show()
        w.farm.shown = part
        for _ in range(4):
            app.processEvents()
            w.resize(size[0], size[1] or w.arrange())
        w.grab().save(str(out / f'{name}.png'))
    game, place = 'C:/Program Files (x86)/Steam/steamapps/common/Stardew Valley', 'D:/Games'
    dress('summer')
    w.game.say('wait', 'Select a folder'); w.place_changed(); take('1_start')
    w.path.show_path(game); w.game.say('wait', 'Checking the game files'); take('2_checking')
    w.game.say('bad', '3 game files are different from the original, for example Portraits/Abigail.xnb. Mods that replace game files cause this. Repair the game: in Steam, right-click '
               'the game, then Properties > Installed Files > Verify integrity. In GOG Galaxy: Manage installation > Verify / Repair.'); take('3_changed_files')
    w.game.say('ok', 'Stardew Valley 1.6.15, all files are correct')
    w.content = w.target = Path(game)
    w.place_path.show_path(place); w.place.say('ok', f'The game goes to {place}/{convert.NAME}'); w.ready(); take('4_ready')
    for part, text, s in (.31, 'Converting the languages', 'spring'), (.68, 'Converting the music', 'summer'), (.86, 'Converting the music', 'fall'), (.94, 'Copying the game', 'winter'):
        dress(s); w.busy(True); w.began = time.monotonic() - 400 * part; w.show_progress(part, text); take(f'5_running_{s}', part)
    dress('summer'); w.ended('ok', convert.finished(w.target, False)); take('6_done', 1)
    w.ended('error', 'RuntimeError: test'); take('7_failed')
    w.place.say('bad', r'The folder D:\My Projects\Documents\Handhelds\Games\PSP\StardewValleyConvertedOutputFolderWithAVeryLongName\Stardew Valley contains other files. Select a different folder.'); take('11_long_path'); take('12_long_path_narrow', size=(500, 0))
    w.save_path.show_path('%AppData%/StardewValley/Saves/Ann_123456789'); w.show_farm(True)
    ann = {'farmer': 'Ann', 'farm': 'Hill', 'year': 3, 'season': 'summer', 'day': 12, 'money': 84812, 'path': place, 'lost': []}
    w.ended('wait', ''); w.place.say('ok', f'The game goes to {place}/{convert.NAME}'); w.farm_read(0, ann, '', ''); take('13_farm')
    w.farm_read(0, {**ann, 'file': 'Hill_123456789.farm', 'lost': ['the co-op player Bob', 'Truffle Cheese x3 (Farm)']}, '', ''); take('14_farm_done'); take('15_farm_narrow', size=(500, 0))
    w.farm_read(0, None, 'There is no saved farm in Saves. Select the folder of one farm. Its name is the name of the farmer and a number, for example Ann_123456789.', ''); take('16_farm_wrong')
    w.show_farm(False)
    take('8_narrow', size=(500, 0)); take('9_small', size=(620, 420)); take('10_large', size=(1500, 760))
    return 0


def selftest(out):
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'selftest.txt', 'wb') as f:
        bad = subprocess.run(convert.tool(['converter/selftest.py']), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT).returncode
    return bad or window(out)


def main():
    a = sys.argv[1:]
    if a[:1] == ['--pictures']: return window(a[1])
    if a[:1] == ['--selftest']: return selftest(Path(a[1]))
    if not a: return window()
    if a[0] != '--step' and '--program' not in a: sys.argv += ['--program', str(PROGRAM)]
    try: return convert.main()
    except convert.Problem as e: return f'ERROR: {e}'


if __name__ == '__main__': sys.exit(main())
