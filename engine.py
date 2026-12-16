"""Weapon engine. It never opens a source save: every step works on a copy."""
import base64, ctypes, datetime, hashlib, json, os, re, shutil, tempfile, time
from collections import Counter
from ctypes import POINTER, byref, c_char_p, c_double, c_int, c_int64, c_void_p
from pathlib import Path

HERE = Path(__file__).resolve().parent
DLL_DIR = None      # set by use_game()
def game_dll_dir(game): return Path(game) / 'Solo_Leveling_ARISE_OVERDRIVE_Data' / 'Plugins' / 'x86_64'
def use_game(game):
    """Point the engine at an installed game; its own sqlcipher.dll is what opens the saves."""
    global DLL_DIR
    if not game or not (game_dll_dir(game) / 'sqlcipher.dll').is_file(): return False
    DLL_DIR = game_dll_dir(game); return True
_cat = json.loads((HERE / 'weapons.json').read_text(encoding='utf8'))
WEAPONS = {w['id']: w for w in _cat['obtainable']}
COSMETICS = {c['id']: c for c in json.loads((HERE / 'cosmetics.json').read_text(encoding='utf8'))}
MATERIALS = {m['id']: m for m in json.loads((HERE / 'materials.json').read_text(encoding='utf8'))}
UP = json.loads((HERE / 'upgrades.json').read_text(encoding='utf8'))   # limits copied from the game's own data
ALL = {int(k): v for k, v in _cat['all'].items()}

OWNED, DELETED, LOADOUT = 'tb_bc88081733', 'tb_8b30e84976', 'tb_957a223c9b'
OWNED_COLS = ['c_9940549f1a', 'c_3536de9619', 'c_f24809310e', 'c_2ccba582ff', 'c_4f4d96ecc9', 'c_46ca2c192a', 'c_50d240c183',
              'c_f52973030c', 'c_57e1533978', 'c_00b83fab96', 'c_99fd752abe', 'c_e3a43fc510', 'c_0f31ae5404']
DELETED_COLS = ['_ID', 'c_9940549f1a', 'c_bb0b53356e', 'c_3536de9619'] + OWNED_COLS[2:] + ['c_d8b54bb629']
SLOTS = ['c_1715ba729a', 'c_bae488e06a']
FRESH = (1, 0, 0, 0, 1, 1, 1, 0)      # identical in every weapon the game itself created in this player's save
DELETE_REASON = 10                    # identical in every deleted-weapon record in this player's save
EPOCH = datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc)


# Real ownership tables (the table other editors call "cosmetics" only holds red notification dots).
CHARS = 'tb_13c52bbaa8'
COS = {'costume': ('tb_166244fbb0', ['c_ecf8212224', 'c_3536de9619', 'c_9398111a4b', 'c_7c18adadfa', 'c_646f788f95', 'c_e3a43fc510', 'c_0f31ae5404'], 3),
       'emote': ('tb_b2bf39bbc2', ['c_20bfd7b86b', 'c_3536de9619', 'c_cf6c6441e3', 'c_e3a43fc510', 'c_0f31ae5404'], 2),
       'profile': ('tb_31beea0a18', ['c_20bfd7b86b', 'c_3536de9619', 'c_4ec2cde1a1', 'c_29b96fe9bd', 'c_e3a43fc510', 'c_0f31ae5404'], 2),
       'title': ('tb_cc2254ea5d', ['c_20bfd7b86b', 'c_3536de9619', 'c_4ec2cde1a1', 'c_f80b15c453', 'c_ea247d8f96', 'c_e3a43fc510', 'c_0f31ae5404'], 2)}
TITLE_NO_EXPIRY = 642815136000000000  # identical in every title the game gave this player

WALLET, GOLD_COL, GOLD, GOLD_MAX = 'tb_e973c32e29', 'c_d1f333420b', 1, 99_999_999   # cap = the game's Common.GoldMaxCount
BAG, BAG_COLS = 'tb_d40f87183c', ['c_20bfd7b86b', 'c_3536de9619', 'c_29b96fe9bd', 'c_4ec2cde1a1', 'c_8eb30bb564', 'c_9e5c145cd6', 'c_e3a43fc510', 'c_0f31ae5404']
BAG_MATERIAL, MATERIAL_MAX = 15, 99_999   # 15 marks every crafting material in this save

# Upgrades: only values the game itself reached in this player's saves, or limits listed in the game's data.
CHAR_COLS = ['c_d4f6740b9b', 'c_3536de9619', 'c_d79538c3b8', 'c_9398111a4b', 'c_a2eedee461', 'c_6873e027d2', 'c_e3aa3bf474', 'c_8ef3c1757a',
             'c_ca8cfac879', 'c_a26c2f0351', 'c_e3a43fc510', 'c_0f31ae5404', 'c_27a0d4359f', 'c_fdc07465a6', 'c_929199996e']
ADV, LEVEL = 5, 6                     # positions of advancement step and level
CHAR2, CHAR2_COLS, PROMO = 'tb_f31af2db6c', ['c_d4f6740b9b', 'c_3536de9619', 'c_1535b8b416', 'c_50d240c183', 'c_e3a43fc510', 'c_0f31ae5404'], 3
SKILL, SKILL_COLS = 'tb_4a8ea3fd02', ['c_547aa5d61c', 'c_d4f6740b9b', 'c_a2eedee461', 'c_bb428f8ca1', 'c_8a8c363d84', 'c_00b83fab96', 'c_e3a43fc510', 'c_0f31ae5404']
ART, ART_COLS = 'tb_adfb9b0bf5', ['c_20bfd7b86b', 'c_3536de9619', 'c_eb64faa203', 'c_4ec2cde1a1', 'c_9e5c145cd6', 'c_57fc1925d1', 'c_41b7848994', 'c_a68fc64cb9', 'c_58016ddb78', 'c_9ce0a33696',
    'c_af44abde72', 'c_7e10178f2d', 'c_a2190a0b12', 'c_412b332f43', 'c_0f563df3b1', 'c_f6e97d8136', 'c_663c1e9b18', 'c_f8ff639e2b', 'c_f867c465f5', 'c_3efe99c714', 'c_4f1283e6d2', 'c_0872398f74',
    'c_597929921b', 'c_4a74dd029c', 'c_3560eda649', 'c_d6e290d47a', 'c_6c1d5d1bd8', 'c_3efad3b667', 'c_e3a43fc510', 'c_0f31ae5404']
SHADOW_LEVEL, SHADOW_PROMO, ADV_MAX, ADV_LEVEL = 50, 3, 9, 50   # ADV_LEVEL: level the game requires for the last advancement step

# Jinwoo's points. The game gives every point to all of his presets at once; skill tree points are also added to a running total in the wallet.
POINTS = {2: ('Stat points', 'c_c982c144a0', None), 3: ('Combat skill points', 'c_418025e253', 'SkillPoint'), 4: ('Weapon skill points', 'c_ac7e41767f', 'WeaponPoint'), 5: ("Monarch skill points", 'c_a9d19edb77', 'SpecialPoint'),
          6: ('[Identity] Skill Scroll', 'c_8ecb8b7c8e', 'IdentityPoint')}
UNLOCKS, UNLOCK_COL = 'tb_5728192105', 'c_a50dcb42a2'      # features the story has opened so far
# Each stat starts at 1, so the game shows one more than the save holds. Order proven by spending 1 to 5 points in the game.
BASE = {11: ('Strength', 'c_7e92e023a5'), 12: ('Vitality', 'c_1c77e26632'), 13: ('Agility', 'c_b91b1c4561'), 14: ('Intelligence', 'c_3cd914b873'), 15: ('Sense', 'c_795582f14f')}
STATS, STAT_MAX = ['c_7e92e023a5', 'c_1c77e26632', 'c_b91b1c4561', 'c_3cd914b873', 'c_795582f14f'], 999      # the game's stat table ends at 999
PRESET_COLS = ['c_1692f32794', 'c_bc37480bfc', 'c_d4f6740b9b', *STATS] + [p[1] for p in POINTS.values()]

class ToolError(Exception):
    pass


# ---------- save key: Rijndael with 256-bit block and key, CBC ----------
_K = b'levelup321'.ljust(32, b'\0')
def _mul(a, b):
    r = 0
    while b:
        if b & 1: r ^= a
        a = (a << 1) ^ (0x11b if a & 128 else 0); b >>= 1
    return r
def _sub(v):
    inv = next((x for x in range(256) if _mul(v, x) == 1), 0); r = 0x63
    for k in range(5): r ^= ((inv << k) | (inv >> (8 - k))) & 255
    return r
_S = [_sub(v) for v in range(256)]

def derive_key(steam_id):
    if not re.fullmatch(r'[0-9]{17}', steam_id):
        raise ToolError('The SteamID must be exactly 17 digits.')
    w, rc = [list(_K[i:i + 4]) for i in range(0, 32, 4)], 1
    while len(w) < 120:
        t = w[-1][:]
        if len(w) % 8 == 0:
            t = [_S[x] for x in t[1:] + t[:1]]; t[0] ^= rc; rc = _mul(rc, 2)
        elif len(w) % 8 == 4: t = [_S[x] for x in t]
        w.append([w[-8][i] ^ t[i] for i in range(4)])
    s = [a ^ b for a, b in zip(steam_id.encode() + bytes([15]) * 15, _K)]
    for r in range(15):
        if r:
            s = [_S[x] for x in s]
            for row, sh in enumerate((0, 1, 3, 4)):
                v = [s[row + 4 * c] for c in range(8)]
                for c, x in enumerate(v[sh:] + v[:sh]): s[row + 4 * c] = x
            if r != 14:
                for c in range(0, 32, 4):
                    a = s[c:c + 4]
                    s[c:c + 4] = [_mul(a[i], 2) ^ _mul(a[(i + 1) % 4], 3) ^ a[(i + 2) % 4] ^ a[(i + 3) % 4] for i in range(4)]
        s = [x ^ w[r * 8 + i // 4][i % 4] for i, x in enumerate(s)]
    return base64.b64encode(bytes(s)).decode()


# ---------- SQLCipher through the game's own DLL ----------
class Database:
    def __init__(self, path, key):
        if not DLL_DIR or not (DLL_DIR / 'sqlcipher.dll').is_file():
            raise ToolError('The game folder has not been set, or the game was moved.')
        ctypes.windll.kernel32.SetDllDirectoryW(str(DLL_DIR))
        L = self.L = ctypes.CDLL(str(DLL_DIR / 'sqlcipher.dll'))
        for f, args, res in [('open_v2', [c_char_p, POINTER(c_void_p), c_int, c_char_p], c_int), ('close', [c_void_p], c_int),
                             ('key', [c_void_p, c_char_p, c_int], c_int), ('errmsg', [c_void_p], c_char_p),
                             ('prepare_v2', [c_void_p, c_char_p, c_int, POINTER(c_void_p), c_void_p], c_int), ('step', [c_void_p], c_int),
                             ('finalize', [c_void_p], c_int), ('column_count', [c_void_p], c_int), ('column_type', [c_void_p, c_int], c_int),
                             ('column_int64', [c_void_p, c_int], c_int64), ('column_double', [c_void_p, c_int], c_double),
                             ('column_blob', [c_void_p, c_int], c_void_p), ('column_bytes', [c_void_p, c_int], c_int),
                             ('bind_int64', [c_void_p, c_int, c_int64], c_int), ('bind_null', [c_void_p, c_int], c_int), ('changes', [c_void_p], c_int)]:
            fn = getattr(L, 'sqlite3_' + f); fn.argtypes, fn.restype = args, res
        self.h = c_void_p()
        if L.sqlite3_open_v2(str(path).encode('utf8'), byref(self.h), 2, None):
            raise ToolError('Could not open the working copy.')
        k = derive_key(key).encode(); L.sqlite3_key(self.h, k, len(k))
        for p in ('cipher_compatibility=4', 'kdf_iter=256000', 'cipher_page_size=4096',
                  'cipher_kdf_algorithm=PBKDF2_HMAC_SHA512', 'cipher_hmac_algorithm=HMAC_SHA512'): self.run('PRAGMA ' + p)
        try: self.run('SELECT count(*) FROM sqlite_master')
        except ToolError:
            self.close(); raise ToolError('This save does not open with that SteamID.') from None

    def run(self, sql, args=()):
        L, st = self.L, c_void_p()
        if L.sqlite3_prepare_v2(self.h, sql.encode('utf8'), -1, byref(st), None):
            raise ToolError(L.sqlite3_errmsg(self.h).decode('utf8', 'replace'))
        try:
            for i, a in enumerate(args, 1):
                L.sqlite3_bind_null(st, i) if a is None else L.sqlite3_bind_int64(st, i, a)
            rows = []
            while (r := L.sqlite3_step(st)) == 100:
                rows.append(tuple(self._value(st, i) for i in range(L.sqlite3_column_count(st))))
            if r != 101: raise ToolError(L.sqlite3_errmsg(self.h).decode('utf8', 'replace'))
            return rows
        finally: L.sqlite3_finalize(st)

    def _value(self, st, i):
        L, t = self.L, self.L.sqlite3_column_type(st, i)
        if t == 5: return None
        if t == 1: return L.sqlite3_column_int64(st, i)
        if t == 2: return L.sqlite3_column_double(st, i)
        p = L.sqlite3_column_blob(st, i); n = L.sqlite3_column_bytes(st, i)
        b = ctypes.string_at(p, n) if p and n else b''
        return b.decode('utf8', 'surrogateescape') if t == 3 else b

    def close(self):
        if self.h: self.L.sqlite3_close(self.h); self.h = c_void_p()

    def snapshot(self):
        names = [r[0] for r in self.run("SELECT name FROM sqlite_master WHERE type='table'")]
        return {n: Counter(self.run(f'SELECT * FROM "{n}"')) for n in names}


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def guess_steam_id(path):
    m = re.findall(r'(?<![0-9])7656[0-9]{13}(?![0-9])', str(path)); return m[-1] if m else ''

def _check_structure(db):
    for t, want in [(OWNED, OWNED_COLS), (DELETED, DELETED_COLS)] + [v[:2] for v in COS.values()] + [(BAG, BAG_COLS), (CHARS, CHAR_COLS), (CHAR2, CHAR2_COLS), (SKILL, SKILL_COLS), (ART, ART_COLS)]:
        if [r[1] for r in db.run(f'PRAGMA table_info("{t}")')] != want:
            raise ToolError('This save has a different structure from the one this tool was checked against (a game update?). Nothing was changed.')
    if not set(SLOTS) <= {r[1] for r in db.run(f'PRAGMA table_info("{LOADOUT}")')}:
        raise ToolError('The loadout table has a different structure. Nothing was changed.')
    if db.run('PRAGMA integrity_check') != [('ok',)]: raise ToolError('This save fails its integrity check. Nothing was changed.')
    scopes = {r[1] for r in db.run(f'SELECT * FROM {OWNED}')}
    if len(scopes) != 1: raise ToolError('Expected exactly one account inside the save.')
    return scopes.pop()

def read_owned(path, steam_id):
    """Return {catalog id: ownership row}, reading a temporary copy."""
    with tempfile.TemporaryDirectory(prefix='slw') as d:
        c = Path(d) / 's.db'; shutil.copyfile(path, c); db = Database(c, steam_id)
        try: _check_structure(db); rows = db.run(f'SELECT * FROM {OWNED}'); cos = read_cosmetics(db)
        finally: db.close()
    return {r[2]: r for r in rows}, *cos

def read_cosmetics(db):
    """Return (owned cosmetic ids, ids of characters the player has)."""
    return ({r[i] for t, _, i in COS.values() for r in db.run(f'SELECT * FROM {t}')},
            {1} | {r[0] for r in db.run(f'SELECT c_9398111a4b FROM {CHARS} WHERE c_d79538c3b8=1')})

def check_cosmetics(have, chars, chosen):
    for c in chosen:
        x = COSMETICS.get(c)
        if not x: raise ToolError(f'{c} is not a cosmetic this tool offers.')
        if c in have: raise ToolError(f"You already own {x['name']}.")
        if x['kind'] == 'costume' and x['owner'] not in chars: raise ToolError(f"You do not have the hunter who wears {x['name']}.")
    return [COSMETICS[c] for c in chosen]

def cosmetic_row(x, iid, scope, t):
    mid = {'costume': (x.get('owner'), x['id'], 1), 'emote': (x['id'],), 'profile': (x['id'], x.get('code')), 'title': (x['id'], 0, TITLE_NO_EXPIRY)}[x['kind']]
    return (iid, scope) + mid + (t, t)

def build_plan(owned, chosen):
    """Return [(new id, old ownership row or None)]; refuse anything the game was never seen doing."""
    plan, fams = [], {}
    for cid in chosen:
        w = WEAPONS.get(cid)
        if not w: raise ToolError(f'{cid} is not an obtainable weapon in the installed game.')
        if w['family'] in fams: raise ToolError(f"Pick only one version of each weapon:\n{fams[w['family']]}\n{w['name']}")
        fams[w['family']] = w['name']
        same = [r for c, r in owned.items() if c in ALL and ALL[c]['family'] == w['family']]
        old = max(same, key=lambda r: ALL[r[2]]['tier'], default=None)   # the game allows several versions; only the best is upgraded
        if old and ALL[old[2]]['tier'] >= w['tier']: raise ToolError(f"You already own {ALL[old[2]]['name']}, which is the same or better than {w['name']}.")
        if old and tuple(old[3:11]) != FRESH:
            raise ToolError(f"{ALL[old[2]]['name']} has been improved in a way this tool has not seen before, so replacing it could lose that progress.")
        plan.append((cid, old))
    return plan

def describe(plan):
    return [f"REPLACE  {ALL[o[2]]['name']}  ->  {WEAPONS[c]['name']}  (stays equipped where the old one was)" if o else f"ADD      {WEAPONS[c]['name']}" for c, o in plan]

def describe_cosmetics(extras): return [f"ADD      {x['name']}  ({x['kind']})" for x in extras]

def read_amounts(path, steam_id):
    """Return {material id: count}, with gold under id 1, from a temporary copy."""
    with tempfile.TemporaryDirectory(prefix='slw') as d:
        c = Path(d) / 's.db'; shutil.copyfile(path, c); db = Database(c, steam_id)
        try: scope = _check_structure(db); return _amounts(db, scope)
        finally: db.close()

def _amounts(db, scope):
    gold = db.run(f'SELECT {GOLD_COL} FROM {WALLET} WHERE c_3536de9619=?', (scope,))
    if len(gold) != 1: raise ToolError('Expected exactly one wallet in the save.')
    return {GOLD: gold[0][0], **_points(db), **{r[3]: r[4] for r in db.run(f'SELECT * FROM {BAG} WHERE c_29b96fe9bd={BAG_MATERIAL}')}}

def _points(db):
    """Return {point id: points left to spend, ('cap', point id): most that can be useful}. Empty if this save does not follow the known rules."""
    have = {r[1] for r in db.run(f'PRAGMA table_info("{LOADOUT}")')}; wallet = {r[1] for r in db.run(f'PRAGMA table_info("{WALLET}")')}
    main = db.run(f'SELECT c_d4f6740b9b FROM {CHARS} WHERE c_d79538c3b8=0')
    if not set(PRESET_COLS) <= have or not {p[1] for p in POINTS.values() if p[2]} <= wallet or len(main) != 1: return {}
    rows = [dict(zip(PRESET_COLS, r)) for r in db.run(f"SELECT {','.join(PRESET_COLS)} FROM {LOADOUT}")]; active = [r for r in rows if r['c_bc37480bfc'] == 1]
    if len(active) != 1 or any(r['c_d4f6740b9b'] != main[0][0] for r in rows) or any(r[c] < 0 for r in rows for c in PRESET_COLS[3:]): return {}
    spent = Counter()
    for preset, skill, level in db.run(f'SELECT c_a2eedee461, c_bb428f8ca1, c_00b83fab96 FROM {SKILL} WHERE c_d4f6740b9b=?', (main[0][0],)):
        if preset >= 0 and str(skill) in UP['tree']: kind, cost = UP['tree'][str(skill)]; spent[preset, kind] += sum(cost[:level])
    out = {}
    for i, (_, col, kind) in POINTS.items():
        if kind:
            earned = {r[col] + spent[r['c_1692f32794'], kind] for r in rows}
            if len(earned) != 1: return {}          # spent + left must be the same in every preset
            room = UP['tree_cost'][kind] - earned.pop()
        else: room = STAT_MAX * len(STATS) - max(r[col] + sum(r[s] for s in STATS) for r in rows)
        out[i] = active[0][col]; out['cap', i] = out[i] + max(room, 0)
    for i, (_, col) in BASE.items(): out[i], out['cap', i] = active[0][col] + 1, STAT_MAX
    out['profile'] = active[0]['c_1692f32794'] + 1; return out

def _trees(db):
    """Return {key: entry} for Jinwoo's skill trees; 'fill' = [(skill id, record id or None, is active skill, top level, points needed)] for the loadout in use."""
    if not _points(db): return {}
    opened = {r[0] for r in db.run(f'SELECT {UNLOCK_COL} FROM {UNLOCKS}')}; out = {}
    who, preset = db.run(f'SELECT c_d4f6740b9b, c_1692f32794 FROM {LOADOUT} WHERE c_bc37480bfc=1')[0]
    have = {r[3]: r for r in db.run(f'SELECT * FROM {SKILL} WHERE c_d4f6740b9b=? AND c_a2eedee461=?', (who, preset))}
    for t in UP['trees']:
        fill, known = [], 0
        for skill, top, active in t['skills']:
            r = have.get(skill); level = r[5] if r else 0; known += level >= top
            if level < top: fill.append((skill, r and r[0], active, top, sum(UP['tree'][str(skill)][1][level:top])))
        n, locked = len(t['skills']), not set(t['need']) <= opened
        out[f"tree:{t['id']}"] = dict(name=t['name'], kind='tree', type='Skill tree', rarity='', group=t['group'], parts=t['parts'], locked=locked, edits=[] if locked else fill, fill=True,
            point=UP['tree'][str(t['skills'][0][0])][0], now=f'{known} of {n} skills maxed', new=f'{n} of {n} skills maxed')
    return out

def check_amounts(now, want):
    """Return [(id, name, old count or None, new count)]; amounts may only go up, within the caps."""
    out = []
    for i, n in sorted(want.items()):
        name, cap = ('Gold', GOLD_MAX) if i == GOLD else (MATERIALS[i]['name'], MATERIAL_MAX) if i in MATERIALS else (None, 0)
        if ('cap', i) in now: name, cap = (POINTS.get(i) or BASE[i])[0], now['cap', i]
        if not name: raise ToolError(f'{i} is not a material this tool offers.')
        if type(n) is not int or not 0 < n <= cap: raise ToolError(f'{name} must be between 1 and {cap:,}.')
        if n <= now.get(i, 0): raise ToolError(f'You already have {now[i]:,} {name}. Amounts can only be raised.')
        out.append((i, name, now.get(i), n))
    return out

def describe_amounts(rows): return [f"RAISE    {n}: {o:,} -> {v:,}" if o is not None else f"ADD      {n} x {v:,}" for _, n, o, v in rows]

def read_upgrades(path, steam_id):
    with tempfile.TemporaryDirectory(prefix='slw') as d:
        c = Path(d) / 's.db'; shutil.copyfile(path, c); db = Database(c, steam_id)
        try: _check_structure(db); return list_upgrades(db)
        finally: db.close()

def list_upgrades(db):
    """Return {key: dict(name, kind, type, rarity, now, new, edits)}; edits = [(table, row id, column position, new value)].
    An entry without edits is already at its limit."""
    out, chars = {}, {r[0]: r for r in db.run(f'SELECT * FROM {CHARS}')}
    promo, skills = {r[0]: r for r in db.run(f'SELECT * FROM {CHAR2}')}, {}
    for r in db.run(f'SELECT * FROM {SKILL}'): skills.setdefault(r[1], []).append(r)
    for i, r in chars.items():
        cid = str(r[3])
        if r[2] == 2 and cid in UP['shadows'] and i in promo:
            p = promo[i][PROMO]; e = [(CHARS, i, LEVEL, SHADOW_LEVEL)] * (r[LEVEL] < SHADOW_LEVEL) + [(CHARS, i, ADV, ADV_MAX)] * (r[ADV] < ADV_MAX) + [(CHAR2, i, PROMO, SHADOW_PROMO)] * (p < SHADOW_PROMO)
            out['shadow:' + cid] = dict(name=UP['shadows'][cid], kind='shadow', type='Shadow', rarity='', edits=e,
                now=f'level {r[LEVEL]}, promotion {p}, advancement {r[ADV]}', new=f'level {SHADOW_LEVEL}, promotion {SHADOW_PROMO}, advancement {ADV_MAX}')
        if r[2] == 1 and r[LEVEL] >= ADV_LEVEL:
            name = UP['hunters'].get(cid, f'Hunter {cid}')
            out['adv:' + cid] = dict(name=name, kind='adv', type='Advancement', rarity='', now=f'advancement {r[ADV]}', new=f'advancement {ADV_MAX}', edits=[(CHARS, i, ADV, ADV_MAX)] * (r[ADV] < ADV_MAX))
            ss = skills.get(i, [])
            if ss and all(str(s[3]) in UP['skills'] for s in ss):
                up = [s for s in ss if UP['skills'][str(s[3])] > 1]; lo, hi = min(s[5] for s in up), max(s[5] for s in up)
                out['skill:' + cid] = dict(name=name, kind='skill', type='Skills', rarity='', now=f'skills {lo}' + (f'-{hi}' if hi > lo else ''), new='skills ' + str(max(UP['skills'][str(s[3])] for s in up)),
                    edits=[(SKILL, s[0], 5, UP['skills'][str(s[3])]) for s in up if s[5] < UP['skills'][str(s[3])]])
    for r in db.run(f'SELECT * FROM {ART}'):
        x = UP['artifacts'].get(str(r[3]))
        if not x: continue
        e, old, new = [], [], []; m, lv = x['main'], r[6]; top = len(m['values']) - 1
        # enhancement only touches the level and the main stat, which has one fixed value per level
        if UP['main_stats'].get(str(r[8])) == m['stat'] and 0 <= lv <= top and r[9] == m['values'][lv]:
            n, show = MAIN_NAMES.get(m['stat'], 'Main stat'), (lambda v: f'{v / 100:g}%') if m['stat'].endswith('R') else (lambda v: f'{v:g}')
            old += [f'Level +{lv}', f'{n} {show(r[9])}']; new += [f'Level +{top}', f"{n} {show(m['values'][top])}"]
            if lv < top: e += [(ART, r[0], 6, top), (ART, r[0], 9, float(m['values'][top]))]
        for lim, k in zip(x['rolls'], (10, 14)):
            rng = lim.get(str(r[k]))
            if not rng or not rng[0] <= r[k + 1] <= rng[1]: break    # a roll this tool cannot explain: leave the artifact alone
            n = STAT_NAMES[UP['stats'][str(r[k])]]; old.append(f'{n} {r[k + 1]:g}'); new.append(f'{n} {rng[1]}')
            if r[k + 1] < rng[1]: e.append((ART, r[0], k + 1, float(rng[1])))
        else:
            o = chars.get(r[5]); who = '' if not o else 'Sung Jinwoo' if o[3] == 1 else UP['hunters'].get(str(o[3]), 'a hunter')
            out[f'art:{r[0]}'] = dict(name=x['name'], kind='art', type=x['type'], rarity=x['rarity'], who=who, now=', '.join(old), new=', '.join(new), edits=e)
    out.update(_trees(db)); return out

MAIN_NAMES = dict(MHPR='Main HP', AttR='Main attack', ArmR='Main defense', AddMHP='Main HP', AddAtt='Main attack', AddArm='Main defense', AddMMP='Main MP')
STAT_NAMES = dict(AddAtt='Attack', AddArm='Defense', AddMHP='HP', Critical='Crit rate', CriDam='Crit damage', ArmPen='Def. penetration', Precision='Precision', CoolRedu='Cooldown', Dam='Damage',
    HealIncreP='Healing given', ReceiveHealIncreP='Healing received', ElementDamFireP='Fire', ElementDamWaterP='Water', ElementDamWindP='Wind', ElementDamLightP='Light', ElementDamDarknessP='Dark')

def check_upgrades(avail, keys):
    for k in keys:
        if k not in avail: raise ToolError(f'{k} is not an upgrade this tool offers for this save.')
        if avail[k].get('locked'): raise ToolError(f"{avail[k]['name']} opens later in the story.")
        if not avail[k]['edits']: raise ToolError(f"{avail[k]['name']} ({avail[k]['type']}) is already at its limit.")
    return [avail[k] for k in keys]

def describe_upgrades(rows): return [f"UPGRADE  {u['name']} ({u['type']}): {u['now']} -> {u['new']}" for u in rows]

def make_copy(source, steam_id, chosen, out_dir, cosmetics=(), amounts=None, upgrades=()):
    """Write the chosen weapons to a NEW file in a new folder. The source is only ever read."""
    source, before_hash = Path(source), sha(source)
    with tempfile.TemporaryDirectory(prefix='slw') as d:
        work = Path(d) / 's.db'; shutil.copyfile(source, work)
        if sha(work) != before_hash: raise ToolError('The save changed while it was being copied. Close the game and try again.')
        db = Database(work, steam_id)
        try:
            scope = _check_structure(db)
            plan = build_plan({r[2]: r for r in db.run(f'SELECT * FROM {OWNED}')}, chosen)
            extras = check_cosmetics(*read_cosmetics(db), sorted(set(cosmetics)))
            amts = check_amounts(_amounts(db, scope), amounts or {})
            ups = check_upgrades(list_upgrades(db), sorted(set(upgrades)))
            if not plan and not extras and not amts and not ups: raise ToolError('Nothing is selected.')
            before = db.snapshot(); want = {t: Counter(c) for t, c in before.items()}
            used = {r[0] for r in before[OWNED]} | {r[1] for r in before[DELETED]}
            loadout_cols = [r[1] for r in db.run(f'PRAGMA table_info("{LOADOUT}")')]
            now = datetime.datetime.now(datetime.timezone.utc)
            ms = (now - EPOCH) // datetime.timedelta(milliseconds=1)
            ticks = lambda t: (t.replace(tzinfo=None) - datetime.datetime(1, 1, 1)) // datetime.timedelta(microseconds=1) * 10
            local, utc = ticks(now.astimezone()), ticks(now)
            log_id = max([r[0] for r in before[DELETED]] + [r[1] for r in before.get('sqlite_sequence', ()) if r[0] == DELETED] + [0])
            used |= {r[0] for t, _, _ in COS.values() for r in before[t]} | {r[0] for r in before[BAG]}
            wallet_cols = [r[1] for r in db.run(f'PRAGMA table_info("{WALLET}")')]
            db.run('BEGIN IMMEDIATE')
            edits = {}
            for t, i, k, v in (e for u in ups if not u.get('fill') for e in u['edits']):
                cols = {CHARS: CHAR_COLS, CHAR2: CHAR2_COLS, SKILL: SKILL_COLS, ART: ART_COLS}[t]
                db.run(f'UPDATE {t} SET {cols[k]}={"CAST(? AS REAL)" if type(v) is float else "?"} WHERE {cols[0]}=?', (int(v), i))
                if db.L.sqlite3_changes(db.h) != 1: raise ToolError('An upgrade matched more than one record. Nothing was changed.')
                edits.setdefault(t, {}).setdefault(i, {})[k] = v
            for t, e in edits.items():
                want[t] = Counter(tuple(e[r[0]].get(k, v) for k, v in enumerate(r)) if r[0] in e else r for r in want[t].elements())
            for n, x in enumerate(extras, len(plan)):
                iid = (ms << 22) | (16384 + n)
                if iid in used: raise ToolError('A generated ID was already in use. Try again.')
                used.add(iid); t, cols, _ = COS[x['kind']]; row = cosmetic_row(x, iid, scope, local)
                db.run(f"INSERT INTO {t} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", row); want[t][row] += 1
            for n, (i, _, had, count) in enumerate(amts, len(plan) + len(extras)):
                if i == GOLD:
                    k = wallet_cols.index(GOLD_COL); w = wallet_cols.index('c_3536de9619')
                    db.run(f'UPDATE {WALLET} SET {GOLD_COL}=? WHERE c_3536de9619=?', (count, scope))
                    want[WALLET] = Counter(r[:k] + (count,) + r[k + 1:] if r[w] == scope else r for r in want[WALLET].elements())
                elif i in POINTS:
                    col, kind = POINTS[i][1:]
                    for t, cols in [(LOADOUT, loadout_cols)] + [(WALLET, wallet_cols)] * bool(kind):
                        k = cols.index(col); db.run(f'UPDATE {t} SET {col}={col}+?', (count - had,))
                        want[t] = Counter(r[:k] + (r[k] + count - had,) + r[k + 1:] for r in want[t].elements())
                elif i in BASE:
                    # spend the profile's own stat points first; what is missing is given to every profile, as the game does
                    k, p, on = loadout_cols.index(BASE[i][1]), loadout_cols.index(POINTS[2][1]), loadout_cols.index('c_bc37480bfc'); cost = count - had
                    extra = max(0, cost - next(r[p] for r in want[LOADOUT].elements() if r[on] == 1))
                    db.run(f'UPDATE {LOADOUT} SET {POINTS[2][1]}={POINTS[2][1]}+?', (extra,)); db.run(f'UPDATE {LOADOUT} SET {POINTS[2][1]}={POINTS[2][1]}-?, {BASE[i][1]}={BASE[i][1]}+? WHERE c_bc37480bfc=1', (cost, cost))
                    want[LOADOUT] = Counter(tuple(v + (extra - cost * (r[on] == 1)) * (x == p) + cost * (x == k and r[on] == 1) if x in (k, p) else v for x, v in enumerate(r)) for r in want[LOADOUT].elements())
                elif had is not None:
                    db.run(f'UPDATE {BAG} SET c_8eb30bb564=? WHERE c_4ec2cde1a1=? AND c_29b96fe9bd=?', (count, i, BAG_MATERIAL))
                    want[BAG] = Counter(r[:4] + (count,) + r[5:] if r[3] == i and r[2] == BAG_MATERIAL else r for r in want[BAG].elements())
                else:
                    iid = (ms << 22) | (16384 + n)
                    if iid in used: raise ToolError('A generated ID was already in use. Try again.')
                    used.add(iid); row = (iid, scope, BAG_MATERIAL, i, count, 0, local, local)
                    db.run(f"INSERT INTO {BAG} ({','.join(BAG_COLS)}) VALUES (?,?,?,?,?,?,?,?)", row); want[BAG][row] += 1
            used |= {r[0] for r in before[SKILL]}; n = len(plan) + len(extras) + len(amts)
            on = loadout_cols.index('c_bc37480bfc')
            for u in (u for u in ups if u.get('fill')):
                # points already there are used first; what is missing is given to every loadout, as the game does
                col = next(p[1] for p in POINTS.values() if p[2] == u['point']); cost = sum(f[4] for f in u['edits']); k, w = loadout_cols.index(col), wallet_cols.index(col)
                left = next(r[k] for r in want[LOADOUT].elements() if r[on] == 1); extra = max(0, cost - left)
                db.run(f'UPDATE {LOADOUT} SET {col}={col}+?', (extra,)); db.run(f'UPDATE {WALLET} SET {col}={col}+?', (extra,)); db.run(f'UPDATE {LOADOUT} SET {col}={col}-? WHERE c_bc37480bfc=1', (cost,))
                want[LOADOUT] = Counter(r[:k] + (r[k] + extra - cost * (r[on] == 1),) + r[k + 1:] for r in want[LOADOUT].elements()); want[WALLET] = Counter(r[:w] + (r[w] + extra,) + r[w + 1:] for r in want[WALLET].elements())
                who, preset = db.run(f'SELECT c_d4f6740b9b, c_1692f32794 FROM {LOADOUT} WHERE c_bc37480bfc=1')[0]
                for skill, rid, active, top, _ in u['edits']:
                    if rid:
                        db.run(f'UPDATE {SKILL} SET c_00b83fab96=?, c_e3a43fc510=?, c_0f31ae5404=? WHERE c_547aa5d61c=?', (top, local, local, rid))
                        want[SKILL] = Counter(r[:5] + (top, local, local) if r[0] == rid else r for r in want[SKILL].elements()); continue
                    iid = (ms << 22) | (16384 + n); n += 1
                    if iid in used: raise ToolError('A generated ID was already in use. Try again.')
                    used.add(iid); row = (iid, who, preset, skill, active, top, local, local)
                    db.run(f"INSERT INTO {SKILL} ({','.join(SKILL_COLS)}) VALUES (?,?,?,?,?,?,?,?)", row); want[SKILL][row] += 1
            for n, (cid, old) in enumerate(plan):
                iid = (ms << 22) | (16384 + n)
                if iid in used: raise ToolError('A generated ID was already in use. Try again.')
                used.add(iid); row = (iid, scope, cid) + FRESH + (local, local)
                db.run(f"INSERT INTO {OWNED} ({','.join(OWNED_COLS)}) VALUES ({','.join('?' * 13)})", row); want[OWNED][row] += 1
                if old:
                    log_id += 1; log = (log_id, old[0], DELETE_REASON) + tuple(old[1:12]) + (utc, None)
                    db.run(f"INSERT INTO {DELETED} ({','.join(DELETED_COLS)}) VALUES ({','.join('?' * len(log))})", log); want[DELETED][log] += 1
                    for s in SLOTS:
                        db.run(f'UPDATE {LOADOUT} SET {s}=? WHERE {s}=?', (iid, old[0])); i = loadout_cols.index(s)
                        want[LOADOUT] = Counter(r[:i] + (iid,) + r[i + 1:] if r[i] == old[0] else r for r in want[LOADOUT].elements())
                    db.run(f'DELETE FROM {OWNED} WHERE c_9940549f1a=?', (old[0],)); want[OWNED] -= Counter([old])
            if log_id and any(o for _, o in plan):
                want['sqlite_sequence'] = Counter([r for r in want['sqlite_sequence'].elements() if r[0] != DELETED] + [(DELETED, log_id)])
            db.run('COMMIT')
        finally: db.close()
        db = Database(work, steam_id)          # reopen from disk, then compare every row of every table
        try:
            after = db.snapshot(); bad = [t for t in set(after) | set(want) if after.get(t) != want.get(t)]
            if bad: raise ToolError('Safety check failed: unexpected differences in ' + ', '.join(bad))
            if db.run('PRAGMA integrity_check') != [('ok',)]: raise ToolError('Safety check failed: the database is damaged.')
            ids = {r[0] for r in after[OWNED]}
            for s in SLOTS:
                i = loadout_cols.index(s)
                if any(r[i] and r[i] not in ids for r in after[LOADOUT]): raise ToolError('Safety check failed: a loadout points at a missing weapon.')
        finally: db.close()
        if sha(source) != before_hash: raise ToolError('The source save changed during the work. Close the game and try again.')
        folder = Path(out_dir) / time.strftime('modified_%Y%m%d_%H%M%S'); (folder / 'original_backup').mkdir(parents=True)
        shutil.copyfile(source, folder / 'original_backup' / source.name); result = folder / source.name; shutil.copyfile(work, result)
        if sha(folder / 'original_backup' / source.name) != before_hash or sha(result) != sha(work): raise ToolError('A file was not written correctly. Do not use this copy.')
    changed = sorted(t for t in after if after[t] != before[t])
    (folder / 'changes.txt').write_text('\n'.join([f'Source: {source.name}', f'Source SHA-256: {before_hash}', '', *describe(plan), *describe_cosmetics(extras), *describe_amounts(amts), *describe_upgrades(ups), '', 'Tables changed: ' + ', '.join(changed),
        f'Tables verified unchanged: {len(after) - len(changed)}']), encoding='utf8')
    return result, describe(plan) + describe_cosmetics(extras) + describe_amounts(amts) + describe_upgrades(ups), changed
