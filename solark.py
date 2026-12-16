"""Solark: save manager window. All save work happens in engine.py (copies) and slots.py (backup, install, undo)."""
import ctypes, re, sys, time
from collections import Counter
from pathlib import Path
from PyQt6.QtCore import QLocale, QPointF, QRectF, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QFontMetrics, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
                             QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QPlainTextEdit, QPushButton, QSpinBox, QStyle, QStyledItemDelegate,
                             QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)
import engine as E
import slots as L

VERSION = '1.0.0'
HERE = Path(__file__).resolve().parent
TEXT, MUTED, DIM = '#ECE8F5', '#A59DB8', '#7F7892'
RARITY = {'Common': '#B9B3C8', 'Rare': '#7FB2FF', 'Epic': '#F08BE6', 'Legendary': '#F2B45C', 'Mythical': '#FF7F7F',
          'S': '#F2B45C', 'A': '#F08BE6', 'B': '#7FB2FF'}
PAGES = {   # key: (title, what it does)
    'home': ('Home', ''),
    'weapon': ('Weapons', 'Tick a weapon to get it. If you own a weaker version, it is swapped and stays equipped.'),
    'costume': ('Outfits and hair', 'Tick an outfit, hairstyle or face accessory to add it to your wardrobe.'),
    'emote': ('Emotes', 'Tick an emote to add it to your collection.'),
    'profile': ('Profile items', 'Tick an icon, border or background to use it on your profile.'),
    'title': ('Titles', 'Tick a title to add it to your collection.'),
    'material': ('Gold and materials', 'Tick an item, then type how many you want to have. Amounts can only go up.'),
    'jinwoo': ('Sung Jinwoo', 'Type the stat you want to see in the game, or add points and spend them there yourself.'),
    'tree': ('Skill trees', 'Tick a tree to learn all of its skills. Points you have are used first, and Solark adds the rest.'),
    'shadow': ('Shadows', 'Tick a shadow to raise it to its highest level and promotion.'),
    'skill': ('Hunter skills', "Tick a hunter to raise all of their skills to the highest level."),
    'adv': ('Advancement', 'Tick a hunter to take them to the last advancement step.'),
    'art': ('Artifacts', 'Tick an artifact to enhance it fully and give both bonus stats the best roll the game allows.')}
WORDS = {'TwoHanded': 'Two-handed', 18: 'Icons', 19: 'Borders', 17: 'Backgrounds', 54: 'Profile cards'}
POINT_USE = {2: 'For his basic stats', 3: 'For the Assassin, Duelist, Elementalist and Ruler trees', 4: 'For the weapon trees: Sword, Dagger, Bow and the rest', 5: "For Physique and Monarch's Awakening", 6: 'Each one unlocks the Overdrive skill of one combat tree'}
STAT_USE = {11: 'Raises attack and damage', 12: 'Raises HP and defense', 13: 'Raises crit rate and crit damage', 14: 'Raises MP and MP recovery', 15: 'Raises precision'}
AMOUNTS, JINWOO = ('material', 'jinwoo'), {**E.BASE, **E.POINTS}
KINDS = {'Crafting': 'Crafting', 'Rune Craft': 'Crafting', 'Potion': 'Crafting', 'Hunter Skill Up': 'Hunters', 'Hunter Upgrade': 'Hunters', 'Artifact Enhance': 'Artifacts', 'Artifact Enchant': 'Artifacts',
         'Shadow Upgrade': 'Shadows', 'Shadow Essence': 'Shadows', 'Shadow Level': 'Shadows'}
UPGRADES = ('shadow', 'skill', 'adv', 'art')
GROUPS = [('', ['home']), ('Collection', ['weapon', 'costume', 'emote', 'profile', 'title']), ('Resources', ['material']), ('Characters', ['jinwoo', 'tree', *UPGRADES])]


def label(text='', name=None, wrap=False):
    w = QLabel(text); w.setWordWrap(wrap)
    if name: w.setObjectName(name)
    return w

def button(text, slot, name=None, tip=None):
    b = QPushButton(text); b.clicked.connect(lambda: slot()); b.setCursor(Qt.CursorShape.PointingHandCursor)
    if name: b.setObjectName(name)
    if tip: b.setToolTip(tip)
    return b

def pretty(line):
    verb, rest = re.sub(r'\s*->\s*', ' → ', line.strip()).split(None, 1)
    return f'{verb.capitalize()} {rest}'.replace('  (', ' (')

def changes(now, new):
    """'level 15, promotion 0' and 'level 50, promotion 3' become 'Level 15 → 50, promotion 0 → 3'; unchanged parts are left out."""
    out = [f'{a} → {b.rsplit(" ", 1)[1]}' for a, b in zip(now.split(', '), new.split(', ')) if a != b]
    main = [x for x in out if x.startswith(('Level +', 'Main '))]; rest = [x for x in out if x not in main]      # artifacts: enhancement on its own line
    text = '\n'.join(', '.join(x) for x in (main, rest) if x); return text[:1].upper() + text[1:]

def when(path): return time.strftime('%d %b, %H:%M', time.localtime(Path(path).stat().st_mtime))

def style(): return (HERE / 'style.qss').read_text(encoding='utf8').replace('%CHECK%', (HERE / 'check.png').as_posix()).replace('%DOWN%', (HERE / 'down.png').as_posix())


class NameCell(QStyledItemDelegate):
    """Name on the first line, a quiet detail under it."""
    def paint(self, p, o, i):
        if o.state & QStyle.StateFlag.State_Selected: p.fillRect(o.rect, QColor('#1D172C'))
        p.save(); p.setPen(QColor('#1D1929')); p.drawLine(o.rect.bottomLeft(), o.rect.bottomRight()); r = o.rect.adjusted(8, 0, -8, 0); sub = i.data(Qt.ItemDataRole.UserRole) or ''; f = QFont(o.font); f.setPixelSize(15)
        p.setFont(f); p.setPen(i.data(Qt.ItemDataRole.ForegroundRole).color()); top = r.adjusted(0, 9, 0, -27) if sub else r
        p.drawText(top, Qt.AlignmentFlag.AlignVCenter, QFontMetrics(f).elidedText(i.text() if hasattr(i, 'text') else i.data(), Qt.TextElideMode.ElideRight, r.width()))
        if sub: f.setPixelSize(13); p.setFont(f); p.setPen(QColor(MUTED)); p.drawText(r.adjusted(0, 30, 0, -7), Qt.AlignmentFlag.AlignVCenter, QFontMetrics(f).elidedText(sub, Qt.TextElideMode.ElideRight, r.width()))
        p.restore()

class NavCell(QStyledItemDelegate):
    """Category name with the number of picked items on the right."""
    def paint(self, p, o, i):
        super().paint(p, o, i); n = i.data(Qt.ItemDataRole.UserRole + 1)
        if not n: return
        p.save(); p.setRenderHint(QPainter.RenderHint.Antialiasing); f = QFont(o.font); f.setPixelSize(12); f.setBold(True); w = max(20, QFontMetrics(f).horizontalAdvance(str(n)) + 12); b = QRectF(o.rect.right() - w - 8, o.rect.center().y() - 9, w, 20)
        p.setBrush(QColor('#B794FF')); p.setPen(Qt.PenStyle.NoPen); p.drawRoundedRect(b, 10, 10); p.setFont(f); p.setPen(QColor('#160E26')); p.drawText(b, Qt.AlignmentFlag.AlignCenter, str(n)); p.restore()


class Job(QThread):
    result = pyqtSignal(object, object)
    def __init__(self, parent, fn): super().__init__(parent); self.fn = fn
    def run(self):
        try: r = (self.fn(), None)
        except Exception as e: r = (None, e)
        self.result.emit(*r)


class Message(QDialog):
    """One dialog for everything: a heading, an optional list, plain text, and clearly named buttons (main one first)."""
    def __init__(self, parent, title, text, buttons=(('OK', 1),), lines=None):
        super().__init__(parent); self.setWindowTitle('Solark'); self.setMinimumWidth(540)
        v = QVBoxLayout(self); v.setContentsMargins(26, 24, 26, 22); v.setSpacing(12); v.addWidget(label(title, 'h2', True))
        if lines:
            box = QPlainTextEdit('\n'.join(lines)); box.setReadOnly(True); box.setFixedHeight(min(260, 34 + 22 * len(lines))); v.addWidget(box)
        t = label(text, 'muted', True); t.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); v.addWidget(t)
        row = QHBoxLayout(); row.addStretch(); v.addSpacing(6); v.addLayout(row)
        for i, (name, code) in reversed(list(enumerate(buttons))):
            b = button(name, lambda c=code: self.done(c), 'main' if i == 0 else None); b.setAutoDefault(i == 0); row.addWidget(b)
            if i == 0: b.setDefault(True); b.setFocus()


class Window(QMainWindow):
    def __init__(self, auto=True):
        super().__init__(); self.setWindowTitle('Solark'); self.setWindowIcon(QIcon(str(HERE / 'solark.ico'))); self.resize(1160, 780); self.setMinimumSize(1010, 680)
        self.path, self.sid, self.data, self.sel, self.kind = None, '', None, {}, 'home'
        self.shown, self.jobs, self.busy, self.running, self.switching = [], set(), False, None, False; self.bars = []
        root = QWidget(); self.setCentralWidget(root); h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        h.addWidget(self._side()); self.stack = QStackedWidget(); h.addWidget(self.stack, 1)
        self.stack.addWidget(self._note()); self.stack.addWidget(self._content()); self.stack.addWidget(self._home())
        self.poll = QTimer(self); self.poll.timeout.connect(self.check_game)
        if auto: self.poll.start(4000); QTimer.singleShot(0, self.start)

    # ---------- layout ----------
    def _side(self):
        s = QFrame(); s.setObjectName('side'); s.setFixedWidth(226); v = QVBoxLayout(s); v.setContentsMargins(12, 18, 12, 12); v.setSpacing(2)
        r = self.devicePixelRatioF(); n = int(42 * r); pic = QLabel()
        p = QPixmap(str(HERE / 'solark_mark.png')).scaled(n, n, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation); p.setDevicePixelRatio(r); pic.setPixmap(p)
        top = QHBoxLayout(); top.addWidget(pic); top.addSpacing(4); top.addWidget(label('Solark', 'brand')); top.addSpacing(4); top.addWidget(label(f'v{VERSION}', 'version')); top.addStretch(); v.addLayout(top)
        self.navs, role, off = {}, Qt.ItemDataRole.UserRole, Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        for g, kinds in GROUPS:
            v.addWidget(label(g, 'group')) if g else v.addSpacing(8); n = QListWidget(); n.setObjectName('nav'); n.setItemDelegate(NavCell(n)); n.setFixedHeight(31 * len(kinds) + 2); n.setHorizontalScrollBarPolicy(off); n.setVerticalScrollBarPolicy(off); v.addWidget(n)
            for k in kinds: i = QListWidgetItem(PAGES[k][0]); i.setData(role, k); n.addItem(i); self.navs[k] = (n, i)
            n.currentItemChanged.connect(lambda i, _: i and not self.switching and self.show_kind(i.data(role)))
        v.addStretch()
        for text, slot in (('Undo last change', self.undo), ('Open backups folder', self.open_backups), ('How it works', self.help)): v.addWidget(button(text, slot, 'link'))
        return s

    def _note(self):
        w = QWidget(); w.setObjectName('page'); v = QVBoxLayout(w); v.setContentsMargins(60, 40, 60, 40); v.addStretch()
        self.n_title, self.n_text = label('', 'h1', True), label('', 'muted', True); self.n_text.setMaximumWidth(560); self.n_row = QHBoxLayout()
        v.addWidget(self.n_title); v.addSpacing(6); v.addWidget(self.n_text); v.addSpacing(16); v.addLayout(self.n_row); v.addStretch(2); return w

    def _content(self):
        w = QWidget(); w.setObjectName('page'); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        body = QVBoxLayout(); body.setContentsMargins(28, 22, 28, 18); body.setSpacing(10); v.addLayout(body, 1)
        self.title, self.about = label('', 'h1'), label('', 'muted', True); body.addWidget(self.title); body.addWidget(self.about); body.addSpacing(6)
        self.chips = QHBoxLayout(); self.chips.setSpacing(6); body.addLayout(self.chips); self.group = ''
        self.q = QLineEdit(); self.q.setPlaceholderText('Search'); self.q.setClearButtonEnabled(True); self.q.setFixedWidth(300); self.q.textChanged.connect(self.fill)
        self.hide_box = QCheckBox(); self.hide_box.setChecked(True); self.hide_box.toggled.connect(self.fill); self.all = button('Tick all shown', self.select_all)
        tools = QHBoxLayout(); tools.addWidget(self.q); tools.addSpacing(10); tools.addWidget(self.hide_box); tools.addStretch(); tools.addWidget(self.all); body.addLayout(tools)
        t = self.table = QTableWidget(); t.verticalHeader().hide(); t.setShowGrid(False); t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); t.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        t.verticalHeader().setDefaultSectionSize(60); t.horizontalHeader().setHighlightSections(False); t.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        t.cellClicked.connect(lambda r, c: self.toggle(r)); t.keyPressEvent = self._keys; t.setItemDelegateForColumn(1, NameCell(t)); t.horizontalHeader().hide(); body.addWidget(t, 1)
        self.empty = label('', 'muted', True); self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter); body.addWidget(self.empty, 1)
        v.addWidget(self._bar()); return w

    def _home(self):
        w = QWidget(); w.setObjectName('page'); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0); body = QVBoxLayout(); body.setContentsMargins(44, 34, 44, 18); body.setSpacing(0); v.addLayout(body, 1)
        body.addWidget(label('What would you like to do?', 'h1')); body.addSpacing(4); body.addWidget(label('Pick a shortcut here, or choose single items from the categories on the left.', 'muted', True)); body.addSpacing(18); self.quick = QVBoxLayout(); self.quick.setSpacing(0); body.addLayout(self.quick); body.addStretch()
        self.saves = QComboBox(); self.saves.setMinimumWidth(250); self.saves.activated.connect(self.pick_save); row = QHBoxLayout(); row.addWidget(label('Your save', 'muted')); row.addSpacing(6); row.addWidget(self.saves); row.addSpacing(6); row.addWidget(button('Refresh', self.reload, tip='Load the newest save again')); row.addStretch(); body.addLayout(row); v.addWidget(self._bar()); return w

    def _bar(self):
        bar = QFrame(); bar.setObjectName('bar'); b = QHBoxLayout(bar); b.setContentsMargins(28, 14, 28, 14); count, state, clear, go = label(), label('', 'muted'), button('Clear all', self.clear), button('Review and apply', self.review, 'main')
        words = QVBoxLayout(); words.setSpacing(1); words.addWidget(count); words.addWidget(state); b.addLayout(words); b.addStretch(); b.addWidget(clear); b.addWidget(go); self.bars.append((count, state, clear, go)); return bar

    def _keys(self, e):
        r = self.table.currentRow()
        if e.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return) and r >= 0: self.toggle(r)
        else: QTableWidget.keyPressEvent(self.table, e)

    def note(self, title, text, *buttons):
        self.n_title.setText(title); self.n_text.setText(text)
        while self.n_row.count():
            x = self.n_row.takeAt(0).widget()
            if x: x.deleteLater()
        for i, (t, f) in enumerate(buttons): self.n_row.addWidget(button(t, f, 'main' if i == 0 else None))
        self.n_row.addStretch(); self.stack.setCurrentIndex(0)

    def ask(self, *a): return Message(self, *a).exec()

    # ---------- background work ----------
    def job(self, fn, done):
        j = Job(self, fn); self.jobs.add(j)
        def end(r, e): j.wait(); self.jobs.discard(j); j.deleteLater(); done(r, e)
        j.result.connect(end); j.start()

    def work(self, text, fn, done):
        self.busy = True; self.centralWidget().setEnabled(False); [b[1].setText(text) for b in self.bars]; QApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)
        def end(r, e): self.busy = False; QApplication.restoreOverrideCursor(); self.centralWidget().setEnabled(True); self.update_bar(); done(r, e)
        self.job(fn, end)

    def closeEvent(self, e):
        if self.busy: return e.ignore()      # never stop halfway through a write
        self.poll.stop(); [j.wait() for j in list(self.jobs)]; e.accept()

    def check_game(self):
        if self.busy: return
        def done(r, e):
            if e or r == self.running: return
            closed, self.running = self.running and not r, r
            if self.busy: return
            self.update_bar()
            if closed and self.data and QApplication.activeModalWidget() is None: self.reload()      # you just played: pick up the new save
        self.job(L.game_running, done)

    # ---------- start and load ----------
    def start(self):
        game = L.find_game()
        if not E.use_game(game): return self.note('Where is the game installed?', 'Solark needs the game folder to open your save. Choose the folder that contains Solo_Leveling_ARISE_OVERDRIVE.exe.', ('Choose game folder', self.pick_game))
        if L.settings().get('game') != str(game): L.remember(game=str(game))
        self.check_game(); self.reload()
        if not L.settings().get('seen_help'): L.remember(seen_help=True); self.help()

    def pick_game(self):
        d = QFileDialog.getExistingDirectory(self, 'Choose the game folder')
        if not d: return
        if not E.use_game(d): return self.ask('That is not the game folder', 'It should contain Solo_Leveling_ARISE_OVERDRIVE.exe. Please try again.')
        L.remember(game=str(Path(d))); self.start()

    def reload(self):
        try: found = L.all_saves()
        except Exception: found = []
        if not found: return self.note('No save found', 'Start the game once and save, then come back and try again.', ('Try again', self.reload), ('Open a save file', self.pick_file))
        slot = self.path.parent if self.path else None; path = next((p for p in found if p.parent == slot), found[0]); many = len({p.parts[-4] for p in found}) > 1
        self.saves.clear()
        for p in found: self.saves.addItem(f'{p.parent.name}, saved {when(p)}' + (f' (account ...{p.parts[-4][-4:]})' if many else ''), str(p))
        self.saves.addItem('Open another file...', ''); self.saves.setCurrentIndex(found.index(path)); self.load(path)

    def pick_save(self, i):
        p = self.saves.itemData(i); self.load(Path(p)) if p else self.pick_file()

    def pick_file(self):
        p, _ = QFileDialog.getOpenFileName(self, 'Open a save file', str(L.SAVES), 'Saves (*.db *.bak)')
        if p:
            p = str(Path(p))
            if self.saves.findData(p) < 0: self.saves.insertItem(0, Path(p).name, p)
            self.load(Path(p))
        self.saves.setCurrentIndex(max(self.saves.findData(str(self.path)), 0))

    def load(self, path):
        sid = E.guess_steam_id(path)
        if not sid:
            sid, ok = QInputDialog.getText(self, 'Solark', 'Which SteamID does this save belong to? (17 digits)'); sid = sid.strip()
            if not ok: return
        keep = self.sel if self.path and path.parent == self.path.parent else {}; self.path, self.sid, self.data, self.sel = path, sid, None, {}; self.note('Loading your save', 'This takes a few seconds.')
        def done(r, e):
            if e: return self.note('This save could not be opened', str(e), ('Try again', self.reload), ('Open another file', self.pick_file), ('Choose game folder', self.pick_game))
            self.data = dict(zip(('owned', 'have', 'chars', 'now', 'ups'), r)); ok = {x['key'] for k in PAGES if k != 'home' for x in self.rows(k) if x['ok']}
            self.sel = {k: v for k, v in keep.items() if k in ok and (v is True or v > self.data['now'].get(int(k[1:]), 0))}; self.show_kind(self.kind)
        self.work('Loading...', lambda: E.read_owned(path, sid) + (E.read_amounts(path, sid), E.read_upgrades(path, sid)), done)

    # ---------- the list ----------
    def cap(self, i): return self.data['now']['cap', i] if i in JINWOO else E.GOLD_MAX if i == E.GOLD else E.MATERIAL_MAX

    def rows(self, kind):
        """Return the items of a category: key, name, sub (detail line), tag (grade or rarity), info (what happens), ok (can be picked), group (sub-category)."""
        d, out = self.data, []
        def add(key, name, sub, tag, info, ok, group): out.append(dict(key=key, name=name, sub=sub, tag=tag, info=info, ok=ok, group=group))
        if kind == 'weapon':
            for w in sorted(E.WEAPONS.values(), key=lambda w: ('SABCDE'.index(w['grade']), w['family'], w['tier'])):
                best = max((E.ALL[c] for c in d['owned'] if c in E.ALL and E.ALL[c]['family'] == w['family']), key=lambda a: a['tier'], default=None); t = WORDS.get(w['type'], w['type'])
                if w['id'] in d['owned']: s, ok = 'You have this', False
                elif best and best['tier'] >= w['tier']: s, ok = 'You have a better version', False
                else:
                    s, ok = f"Replaces {best['name']}" if best else 'New weapon', True
                    try: E.build_plan(d['owned'], [w['id']])
                    except E.ToolError: s, ok = 'Your version has been improved, so it is kept', False
                add(w['id'], w['name'], f"{t}, {w['element']}", w['grade'], s, ok, t)
        elif kind == 'material':
            have = d['now'].get(E.GOLD, 0); add(f'm{E.GOLD}', 'Gold', 'Currency', '', f'You have {have:,}', have < E.GOLD_MAX, 'Gold')
            for m in sorted(E.MATERIALS.values(), key=lambda m: (d['now'].get(m['id'], 0), m['name'])): have, g = d['now'].get(m['id'], 0), KINDS.get(m['group'], 'Other'); add(f"m{m['id']}", m['name'], f'For {g.lower()}', m['rarity'], f'You have {have:,}' if have else 'You have none', have < E.MATERIAL_MAX, g)
        elif kind == 'jinwoo':
            for i, x in JINWOO.items():
                if i in d['now']: add(f'm{i}', x[0], POINT_USE.get(i, STAT_USE.get(i)), '', f"{d['now'][i]:,} left to spend" if i in E.POINTS else f"{d['now'][i]:,} now", d['now'][i] < self.cap(i), 'Points to spend' if i in E.POINTS else 'Stats')
        elif kind == 'tree':
            for k, u in d['ups'].items():
                if u['kind'] == 'tree': add(k, u['name'], ' and '.join(u['parts']), '', 'Opens later in the story' if u['locked'] else f"{u['now']}" if u['edits'] else 'All skills learned', bool(u['edits']), u['group'])
        elif kind in E.COS:
            for c in E.COSMETICS.values():
                if c['kind'] != kind: continue
                who = 'Sung Jinwoo' if c.get('owner') == 1 else E.UP['hunters'].get(str(c.get('owner')), 'Other'); s, ok = 'New', True
                if c['id'] in d['have']: s, ok = 'You have this', False
                elif kind == 'costume' and c['owner'] not in d['chars']: s, ok = f'You need {who} first', False
                src = c['source'] if c['source'].startswith('Not ') else 'From: ' + c['source'] if c['source'] else ''
                add(c['id'], c['name'], f"{who}, {c.get('part', 'outfit')}. {src}" if kind == 'costume' else src, c['rarity'], s, ok, who if kind == 'costume' else WORDS.get(c.get('code'), 'Other') if kind == 'profile' else '')
            out.sort(key=lambda r: not r['ok'])
        else:
            for k, u in sorted(d['ups'].items(), key=lambda x: (not x[1]['edits'], x[1].get('who') != 'Sung Jinwoo', not x[1].get('who'), x[1].get('who', ''), x[1]['name'])):
                if u['kind'] != kind: continue
                who = u.get('who', ''); add(k, u['name'], (f"{u['type']}, worn by {who}" if who else f"{u['type']}, not worn") if kind == 'art' else '', u['rarity'], changes(u['now'], u['new']) if u['edits'] else 'Already at the maximum', bool(u['edits']), (who or 'Not worn') if kind == 'art' else '')
        return out

    def shortcuts(self):
        """Return [(title, detail, {key: value})] for Home; only things that can still be raised."""
        ok = lambda k: [r for r in self.rows(k) if r['ok']]; up = [r['key'] for k in ('skill', 'adv', 'shadow') for r in ok(k)]; art = [r['key'] for r in ok('art') if r['group'] != 'Not worn']; best = {}
        for r in ok('weapon'):
            if r['info'].startswith('Replaces') and E.WEAPONS[r['key']]['tier'] > E.WEAPONS.get(best.get(E.WEAPONS[r['key']]['family']), {'tier': -1})['tier']: best[E.WEAPONS[r['key']]['family']] = r['key']
        mats = [r['key'] for r in ok('material') if r['info'] == 'You have none']; gold = ok('material')[:1]; n = lambda x, one, many: f'{len(x)} {one if len(x) == 1 else many}'
        tree = [r['key'] for r in ok('tree')]
        return [('Max my hunters and shadows', f"Skills, advancement and shadow levels. {n(up, 'upgrade', 'upgrades')} left.", {k: True for k in up}),
                ('Upgrade my weapons', f"Swap each weapon you own for its best version. {n(best, 'weapon', 'weapons')} left.", {k: True for k in best.values()}),
                ('Perfect the artifacts I wear', f"Enhance them fully, with the best bonus stats. {n(art, 'artifact', 'artifacts')} left.", {k: True for k in art}),
                ("Fill Jinwoo's skill trees", f"Learn every combat, weapon and Monarch skill. {n(tree, 'tree', 'trees')} left.", {k: True for k in tree}),
                ('Get every missing material', f"Adds 999 of each one you have none of. {n(mats, 'material', 'materials')} missing.", {k: 999 for k in mats}),
                ('Fill up my gold', f"From {self.data['now'].get(E.GOLD, 0):,} to the game's limit of {E.GOLD_MAX:,}.", {g['key']: E.GOLD_MAX for g in gold if g['key'] == f'm{E.GOLD}'})]

    def show_home(self):
        while self.quick.count(): self.quick.takeAt(0).widget().deleteLater()
        for title, detail, picks in self.shortcuts():
            on = bool(picks) and all(k in self.sel for k in picks); f = QFrame(); f.setObjectName('quick'); h = QHBoxLayout(f); h.setContentsMargins(0, 14, 0, 14); t = QVBoxLayout(); t.setSpacing(2); t.addWidget(label(title, 'h3')); t.addWidget(label(detail if picks else 'All done. There is nothing left to raise.', 'muted')); h.addLayout(t, 1)
            b = button('Added' if on else 'Add' if picks else 'Done', lambda p=picks, o=on: self.quick_pick(p, o), 'picked' if on else None); b.setFixedWidth(104); b.setEnabled(bool(picks)); b.setAccessibleName(f'{title}: {"remove" if on else "add"}'); b.setToolTip('Click to remove it again' if on else ''); h.addWidget(b); self.quick.addWidget(f)
        self.stack.setCurrentIndex(2); self.update_bar()

    def quick_pick(self, picks, on):
        if on: [self.sel.pop(k, None) for k in picks]
        else:
            fam = {E.WEAPONS[k]['family'] for k in picks if k in E.WEAPONS}; self.sel = {k: v for k, v in self.sel.items() if k not in E.WEAPONS or E.WEAPONS[k]['family'] not in fam}; self.sel.update(picks)
        self.show_home()

    def show_kind(self, kind):
        self.kind, self.switching = kind, True
        for k, (n, i) in self.navs.items():
            if k == kind: n.setCurrentItem(i)
            elif n is not self.navs[kind][0]: n.setCurrentItem(None); n.clearSelection()
        self.switching = False
        if not self.data: return
        if kind == 'home': return self.show_home()
        self.stack.setCurrentIndex(1); self.title.setText(PAGES[kind][0]); self.about.setText(PAGES[kind][1] + (f" This changes profile {self.data['now']['profile']}, the one you use in the game." if kind in ('jinwoo', 'tree') and 'profile' in self.data['now'] else '')); self.all.setVisible(kind not in ('weapon', *AMOUNTS)); self.group = ''
        self.hide_box.setText('Hide what is full' if kind == 'material' else 'Hide what is maxed' if kind in ('tree', *UPGRADES) else 'Hide what I have')
        self.q.blockSignals(True); self.q.clear(); self.q.blockSignals(False); self.make_chips(); self.fill(); self.table.scrollToTop()

    def make_chips(self):
        """Sub-categories: buttons when they fit on one line, otherwise a drop-down."""
        while self.chips.count():
            x = self.chips.takeAt(0).widget()
            if x: x.hide(); x.deleteLater()
        names = [g for g, _ in Counter(r['group'] for r in self.rows(self.kind)).most_common() if g]
        if self.kind == 'art': names = list(dict.fromkeys(r['group'] for r in self.rows('art')))
        if len(names) < 2: return
        def choose(g): self.group = g; self.fill(); self.table.scrollToTop()
        if sum(len(n) + 5 for n in names) < 96:
            bg = QButtonGroup(self.table)
            for n in ['All'] + names: b = button(n, lambda g='' if n == 'All' else n: choose(g), 'chip'); b.setCheckable(True); b.setChecked(n == 'All'); bg.addButton(b); self.chips.addWidget(b)
        else: c = QComboBox(); c.setMinimumWidth(300); c.addItems(['Everyone' if self.kind in ('art', 'costume') else 'All kinds'] + names); c.activated.connect(lambda i: choose(names[i - 1] if i else '')); self.chips.addWidget(c)
        self.chips.addStretch()

    def fill(self, *_):
        if not self.data or self.kind == 'home': return
        t, q, every = self.table, self.q.text().lower().strip(), self.rows(self.kind)
        self.shown = [r for r in every if (r['ok'] or not self.hide_box.isChecked()) and self.group in ('', r['group']) and q in f"{r['name']} {r['sub']} {r['tag']}".lower()]
        t.setUpdatesEnabled(False); t.clear(); t.setColumnCount(5); t.setRowCount(len(self.shown))
        for n, r in enumerate(self.shown):
            for c, (text, col) in enumerate((('', TEXT), (r['name'], TEXT), (r['tag'] + (' grade' if self.kind == 'weapon' else ''), RARITY.get(r['tag'], MUTED)), (r['info'], TEXT if self.kind in UPGRADES else MUTED), ('', TEXT))):
                i = QTableWidgetItem(text); i.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable); i.setForeground(QColor(col if r['ok'] else DIM)); t.setItem(n, c, i)
                if c == 1: i.setData(Qt.ItemDataRole.UserRole, r['sub'])
            self.paint(n)
        h, mode = t.horizontalHeader(), QHeaderView.ResizeMode; h.setSectionResizeMode(mode.ResizeToContents); h.setSectionResizeMode(0, mode.Fixed); t.setColumnWidth(0, 46); h.setSectionResizeMode(1, mode.Stretch); t.setColumnHidden(4, self.kind not in AMOUNTS); t.setColumnHidden(2, not any(r['tag'] for r in self.shown))
        if self.kind in AMOUNTS: h.setSectionResizeMode(4, mode.Fixed); t.setColumnWidth(4, 180)
        t.setUpdatesEnabled(True); t.setVisible(bool(self.shown)); self.empty.setVisible(not self.shown); self.all.setEnabled(any(r['ok'] for r in self.shown))
        self.empty.setText('Nothing matches your search.' if q else 'All done. There is nothing left to add or raise here.' if every else 'Your save has nothing here yet.'); self.update_bar()

    def paint(self, r):
        x = self.shown[r]; key, on = x['key'], x['key'] in self.sel
        if x['ok']: self.table.item(r, 0).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        if self.kind not in AMOUNTS: return
        if on and not self.table.cellWidget(r, 4):
            i = int(key[1:]); s = QSpinBox(); s.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)); s.setRange(self.data['now'].get(i, 0) + 1, self.cap(i)); s.setGroupSeparatorShown(True); s.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            s.setValue(self.sel[key]); s.setToolTip(f'Up to {self.cap(i):,}'); s.setAccessibleName(f"New total for {x['name']}"); s.valueChanged.connect(lambda v, k=key: self.sel.__setitem__(k, v)); self.table.setCellWidget(r, 4, s)
        elif not on: self.table.removeCellWidget(r, 4)

    def toggle(self, r):
        key = self.shown[r]['key']
        if not self.shown[r]['ok']: return
        if key in self.sel: del self.sel[key]
        elif key == 'm6': self.sel[key] = self.data['now'][6] + 1
        elif self.kind == 'jinwoo': i = int(key[1:]); self.sel[key] = min(self.cap(i), self.data['now'][i] + 100) if i in E.BASE else self.cap(i) if E.POINTS[i][2] else min(self.cap(i), self.data['now'][i] + 500)
        elif self.kind == 'material': i = int(key[1:]); self.sel[key] = self.cap(i) if i == E.GOLD or self.data['now'].get(i, 0) >= 9999 else 9999
        else:
            if self.kind == 'weapon':      # only one version of each weapon
                for k in [k for k in self.sel if k in E.WEAPONS and E.WEAPONS[k]['family'] == E.WEAPONS[key]['family']]: del self.sel[k]
            self.sel[key] = True
        for i in range(len(self.shown)): self.paint(i)
        box = self.table.cellWidget(r, 4) if self.kind in AMOUNTS else None
        for i in range(len(self.shown) if box else 0):
            other = self.table.cellWidget(i, 4)
            if other: other.lineEdit().deselect()
        if box: box.setFocus(); box.selectAll()
        self.update_bar()

    def select_all(self):
        self.sel.update({r['key']: True for r in self.shown if r['ok']})
        for i in range(len(self.shown)): self.paint(i)
        self.update_bar()

    def clear(self): self.sel = {}; self.show_home() if self.kind == 'home' else self.fill()

    def belongs(self, key, kind):
        if kind == 'weapon': return key in E.WEAPONS
        if kind in AMOUNTS: return str(key)[0] == 'm' and (int(key[1:]) in JINWOO) == (kind == 'jinwoo')
        if kind in E.COS: return key in E.COSMETICS and E.COSMETICS[key]['kind'] == kind
        return str(key).startswith(kind + ':')

    def update_bar(self):
        n = len(self.sel)
        for count, state, clear, go in self.bars:
            count.setText(f'{n} change{"s" * (n > 1)} ready' if n else 'Nothing picked yet'); go.setEnabled(bool(n)); clear.setVisible(bool(n))
            state.setText('The game is open. Close it before you apply.' if self.running else 'Your game has not changed yet.' if n else 'Your game only changes when you choose Review and apply.')
        for k, (_, i) in self.navs.items(): i.setData(Qt.ItemDataRole.UserRole + 1, 0 if k == 'home' else sum(self.belongs(s, k) for s in self.sel))

    # ---------- apply and undo ----------
    def picks(self):
        s = self.sel; return dict(chosen=sorted(k for k in s if k in E.WEAPONS), cosmetics=sorted(k for k in s if k in E.COSMETICS),
                                  amounts={int(k[1:]): v for k, v in s.items() if str(k)[0] == 'm'}, upgrades=sorted(k for k in s if k in self.data['ups']))

    def review(self):
        if self.running and L.in_slot(self.path): return self.ask('Close the game first', 'Save your progress in the game and close it completely. Then come back here: your picks stay ready.')
        p, d = self.picks(), self.data
        try: lines = (E.describe(E.build_plan(d['owned'], p['chosen'])) + E.describe_cosmetics(E.check_cosmetics(d['have'], d['chars'], p['cosmetics']))
                      + E.describe_amounts(E.check_amounts(d['now'], p['amounts'])) + E.describe_upgrades(E.check_upgrades(d['ups'], p['upgrades'])))
        except E.ToolError as e: return self.ask('These changes cannot be made', str(e))
        lines, slot = [pretty(x) for x in lines], L.in_slot(self.path); n = len(lines)
        text = ('Solark backs up your whole save first, so you can undo this later. Keep the game closed until it is done.' if slot
                else "This file is not in the game's save folder, so Solark will save a changed copy and leave this file alone.")
        code = self.ask(f'Apply {"this change" if n == 1 else f"these {n} changes"}?', text, ([('Apply to my save', 1)] if slot else []) + [('Save a copy only', 2), ('Cancel', 0)], lines)
        if code: self.apply(p, lines, code == 1)

    def apply(self, p, lines, put):
        path, sid = self.path, self.sid
        def run():
            if put: L.need_closed()
            out, _, _ = E.make_copy(path, sid, p['chosen'], L.COPIES, p['cosmetics'], p['amounts'], p['upgrades'])
            if put: L.install(out, path, E.sha(out.parent / 'original_backup' / path.name), lines)
            return out
        def done(out, e):
            if e: return self.ask('The changes were not applied', str(e))
            self.sel = {}
            if put: self.kind = 'home'; self.reload(); self.ask('Done', 'Your changes are in. You can start the game now.\n\nIf something looks wrong, close the game without saving and choose Undo last change.')
            else: self.show_kind(self.kind)
            if not put and self.ask('Copy saved', f'Your own save was not changed.\n\n{out}', (('Open folder', 1), ('Close', 0))): QDesktopServices.openUrl(QUrl.fromLocalFile(str(out.parent)))
        self.work('Applying your changes...', run, done)

    def undo(self):
        def found(r, e):
            if e: none = 'no install' in str(e); return self.ask('Nothing to undo' if none else 'Cannot undo right now', 'You have not applied any changes with Solark yet.' if none else str(e))
            folder, rec, played = r; text = 'Your save goes back to how it was before these changes. Your current save is backed up first.'
            if played: text += '\n\nYou have played since then. Everything you did after these changes will be undone too.'
            if not self.ask(f"Undo the changes from {rec['time']}?", text, (('Undo changes', 1), ('Cancel', 0)), rec['changes']): return
            def done(r, e):
                if e: return self.ask('Undo stopped', str(e))
                self.reload(); self.ask('Undone', f'Your earlier save is back.\n\nThe save it replaced is kept in:\n{r[0]}')
            self.work('Undoing...', lambda: L.undo(folder), done)
        self.work('Checking...', lambda: (L.need_closed(), L.last_install())[1], found)

    def open_backups(self): L.BACKUPS.mkdir(parents=True, exist_ok=True); QDesktopServices.openUrl(QUrl.fromLocalFile(str(L.BACKUPS)))

    def help(self):
        self.ask('How Solark works', '1.  Pick what you want: use a shortcut on Home, or tick items in a category.\n2.  Close the game.\n3.  Choose Review and apply.\n4.  Start the game and enjoy.\n\n'
                 "Your whole save is backed up before every change. If you don't like the result, choose Undo last change.\n\n"
                 'Paid DLC and items that can be moved to your Steam inventory are not offered.\n\n'
                 "Solark is a fan-made tool for your own single-player save. It is not made or supported by the game's developers.\n\n"
                 f'Version {VERSION}. Free and open source (GPL-3): github.com/GlitchedAdi/Solo-Leveling-Arise-Editor', (('Got it', 1),))


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Solark.SaveManager')   # own taskbar icon
    app = QApplication(sys.argv); app.setStyle('Fusion'); app.setWindowIcon(QIcon(str(HERE / 'solark.ico'))); app.setStyleSheet(style())
    w = Window(); w.show(); sys.exit(app.exec())

if __name__ == '__main__': main()
