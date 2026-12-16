"""Install a checked copy into the game's save slot, and undo it. Every change is preceded by a full, verified slot backup."""
import json, os, re, shutil, subprocess, time, winreg
from pathlib import Path
from engine import ToolError, sha, game_dll_dir

SAVES = Path.home() / r'AppData\LocalLow\NetmarbleNeo\Solo_Leveling_ARISE_OVERDRIVE'
HOME = Path.home() / 'Documents' / 'Solark'
BACKUPS, COPIES, SETTINGS = HOME / 'Backups', HOME / 'Copies', HOME / 'settings.json'
RECORD = 'install.json'

def game_running():
    r = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True, errors='replace', creationflags=0x08000000)
    if r.returncode or not r.stdout.strip(): raise ToolError('Could not check whether the game is closed. Nothing was changed.')
    return 'solo_leveling_arise' in r.stdout.lower()

def need_closed():
    if game_running(): raise ToolError('The game is still running. Save, close it completely, then try again.')

def newest(slot=None):
    """The active save: the newest LocalSave_*.db in the given slot, or in any slot."""
    files = list(Path(slot).glob('LocalSave_*.db')) if slot else [p for p in SAVES.glob('*/SaveFolder/Slot*/LocalSave_*.db') if re.fullmatch('[0-9]{17}', p.parts[-4])]
    if not files: raise ToolError('No save was found in the game folder.')
    return max(files, key=lambda p: p.stat().st_mtime_ns)

def all_saves():
    """The active save of every slot, newest first."""
    out = [newest(d) for d in SAVES.glob('*/SaveFolder/Slot*') if re.fullmatch('[0-9]{17}', d.parts[-3]) and any(d.glob('LocalSave_*.db'))]
    return sorted(out, key=lambda p: p.stat().st_mtime_ns, reverse=True)

def settings():
    try: return json.loads(SETTINGS.read_text(encoding='utf8'))
    except (OSError, ValueError): return {}

def remember(**kw):
    HOME.mkdir(parents=True, exist_ok=True); SETTINGS.write_text(json.dumps({**settings(), **kw}, indent=1), encoding='utf8')

def _keys(root, path):
    try:
        with winreg.OpenKey(root, path) as k:
            for i in range(winreg.QueryInfoKey(k)[0]): yield path + '\\' + winreg.EnumKey(k, i)
    except OSError: return

def _value(root, path, name):
    try:
        with winreg.OpenKey(root, path) as k: return str(winreg.QueryValueEx(k, name)[0])
    except OSError: return ''

def find_game():
    """Look where Windows and Steam list installed games. Returns the game folder or None."""
    spots = [settings().get('game', '')]
    for k in _keys(winreg.HKEY_CURRENT_USER, r'System\GameConfigStore\Children'):
        exe = _value(winreg.HKEY_CURRENT_USER, k, 'MatchedExeFullPath')
        if 'solo_leveling_arise' in exe.lower(): spots.append(str(Path(exe).parent))
    try:   # Windows' own list of programs that have been run
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache') as k:
            for i in range(winreg.QueryInfoKey(k)[1]):
                exe = re.sub(r'\.exe\..*$', '.exe', winreg.EnumValue(k, i)[0], flags=re.I)
                if exe.lower().endswith('solo_leveling_arise_overdrive.exe'): spots.append(str(Path(exe).parent))
    except OSError: pass
    steam = _value(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath')
    if steam:
        libs = [steam]
        try: libs += [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]+)"', (Path(steam) / 'steamapps/libraryfolders.vdf').read_text(encoding='utf8', errors='replace'))]
        except OSError: pass
        for lib in libs: spots += [str(p) for p in (Path(lib) / 'steamapps/common').glob('*olo*eveling*')]
    return next((Path(s) for s in spots if s and (game_dll_dir(s) / 'sqlcipher.dll').is_file()), None)

def in_slot(path): return SAVES.resolve() in Path(path).resolve().parents and Path(path).parent.name.startswith('Slot')

def listing(folder): return {p.relative_to(folder).as_posix(): sha(p) for p in sorted(Path(folder).rglob('*')) if p.is_file()}

def backup(slot, why):
    base = BACKUPS / time.strftime(f'%Y-%m-%d_%H%M%S_{why}'); folder, n = base, 1
    while folder.exists(): n += 1; folder = Path(f'{base}_{n}')
    folder.mkdir(parents=True); state = listing(slot); shutil.copytree(slot, folder / slot.name)
    if listing(folder / slot.name) != state or listing(slot) != state: raise ToolError('The backup did not match your save slot, so nothing was changed.')
    return folder, state

def put(source, target):
    """Replace target in one step, so a failure can never leave a half-written save."""
    tmp = target.with_name(target.name + '.tooltmp')
    try:
        shutil.copy2(source, tmp)
        if sha(tmp) != sha(source): raise ToolError('A file was not written correctly. Nothing was replaced.')
        os.replace(tmp, target)
    finally: tmp.unlink(missing_ok=True)

def check_install(source, source_hash):
    source = Path(source); need_closed()
    if not in_slot(source): raise ToolError("This copy was not made from a save in the game's own folder, so it cannot be installed. Use 'Open newest save' first.")
    if not source.is_file() or newest(source.parent) != source or sha(source) != source_hash:
        raise ToolError("You have played since this copy was made, so installing it would lose that progress.\n\nClick 'Open newest save' and make a new copy.")

def install(copy, source, source_hash, lines):
    copy, source = Path(copy), Path(source); check_install(source, source_hash); done = sha(copy)
    folder, _ = backup(source.parent, 'before_install'); check_install(source, source_hash)
    (folder / RECORD).write_text(json.dumps(dict(slot=str(source.parent), file=source.name, installed=done, time=time.strftime('%d %b %Y, %H:%M'), changes=lines, undone=False), ensure_ascii=False, indent=1), encoding='utf8')
    try:
        put(copy, source); os.utime(source)
        if sha(source) != done: raise ToolError('The installed file does not match.')
    except Exception as e:
        _mark(folder); raise ToolError(f'Installing failed: {e}\n\nYour backup is in:\n{folder}') from None
    return folder

def _mark(folder):
    p = folder / RECORD; r = json.loads(p.read_text(encoding='utf8')); r['undone'] = True; p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding='utf8')

def last_install():
    """Return (backup folder, record, played since) for the newest install that has not been undone."""
    for p in sorted(BACKUPS.glob(f'*/{RECORD}'), key=lambda p: p.stat().st_ctime_ns, reverse=True):
        r = json.loads(p.read_text(encoding='utf8'))
        if r['undone']: continue
        slot = Path(r['slot'])
        if not in_slot(slot / r['file']): raise ToolError('The backup record points outside the save folder. Nothing was changed.')
        return p.parent, r, sha(newest(slot)) != r['installed']
    raise ToolError('There is no install to undo.')

def undo(folder):
    """Put the whole slot back exactly as it was before that install; the current slot is backed up first."""
    need_closed(); found, r, _ = last_install()
    if found != Path(folder): raise ToolError('Something changed. Click Undo again.')
    slot = Path(r['slot']); old = found / slot.name; target = listing(old)
    if not any(re.fullmatch(r'LocalSave_.*\.db', n) for n in target): raise ToolError('The backup is incomplete. Nothing was changed.')
    safe, now = backup(slot, 'before_undo'); need_closed()
    try:
        for n, h in target.items():
            if now.get(n) != h: put(old / n, slot / n)
        for n in set(now) - set(target): (slot / n).unlink()
        if listing(slot) != target: raise ToolError('the slot does not match the backup')
    except Exception as e: raise ToolError(f'Undo did not finish: {e}\n\nDo not start the game yet. Your current save is safe in:\n{safe}') from None
    _mark(found); return safe, newest(slot)
