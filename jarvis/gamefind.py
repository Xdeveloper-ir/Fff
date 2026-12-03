"""Finds installers/games on the user's drives from natural Persian/English descriptions."""
import difflib, os, re, string
from .textfa import norm

SKIP = {"windows", "program files", "program files (x86)", "$recycle.bin", "system volume information", "programdata",
        "appdata", "node_modules", ".git", "recovery", "perflogs"}
ALIASES = {"هلو": "halo", "گیرز اف وار": "gears of war", "گیرز آف وار": "gears of war", "گیرز": "gears",
           "جی تی ای": "gta", "گتا": "gta", "فیفا": "fifa", "کال اف دیوتی": "call of duty", "نید فور اسپید": "need for speed",
           "مورتال کامبت": "mortal kombat", "اسسینز کرید": "assassins creed", "رزیدنت ایول": "resident evil",
           "ماینکرفت": "minecraft", "کانتر": "counter strike", "کانتر استرایک": "counter strike", "پرنس آف پرشیا": "prince of persia",
           "فار کرای": "far cry", "واچ داگز": "watch dogs", "ویچر": "witcher", "اسکایریم": "skyrim", "دوم": "doom"}
FA2LA = dict(zip("ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی", ["a", "b", "p", "t", "s", "j", "ch", "h", "kh", "d", "z", "r", "z", "zh", "s", "sh", "s",
                                                       "z", "t", "z", "a", "gh", "f", "gh", "k", "g", "l", "m", "n", "v", "h", "y"]))
FA2LA.update({"آ": "a", "ئ": "y", "ء": "", "ۀ": "h"})


def skeleton(s):
    """Consonant skeleton, so 'هلو' ~ 'halo' and 'گیرز اف وار' ~ 'gears of war'."""
    s = norm(s)
    out = "".join(FA2LA.get(c, c) for c in s)
    out = re.sub(r"[^a-z]", "", out)
    out = out.replace("kh", "k").replace("gh", "g").replace("sh", "s").replace("ch", "c").replace("zh", "z")
    out = re.sub(r"[aeiouwyvh]", "", out)
    out = out.replace("z", "s").replace("q", "g").replace("c", "k")
    return re.sub(r"(.)\1+", r"\1", out)


def key(s):
    return re.sub(r"[\s_\-\.]+", "", norm(s))


def expand_game(name):
    n = norm(name)
    for fa, la in sorted(ALIASES.items(), key=lambda x: -len(x[0])):
        if fa in n:
            n = n.replace(fa, la)
    return n


ROMAN = {"ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8", "ix": "9", "x": "10"}


def digits(s):
    n = norm(s)
    out = set(re.findall(r"\d+", n))
    out |= {ROMAN[w] for w in re.findall(r"[a-z]+", n) if w in ROMAN}
    return out


def score(query, candidate):
    q, c = expand_game(query), norm(candidate)
    dq = digits(q)
    if dq and not dq <= digits(c):
        return 0.0
    qt = re.sub(r"\d+", "", q).strip()
    if qt and key(qt) in key(c):
        return 1.0
    sq, sc = skeleton(re.sub(r"\d+", "", q)), skeleton(re.sub(r"\d+", "", c))
    if not sq or not sc:
        return 0.0
    if sq in sc:
        return 0.9
    return difflib.SequenceMatcher(None, sq, sc).ratio()


def drives():
    if os.name == "nt":
        return [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
    return ["/"]


def walk_dirs(root, depth):
    """Yield directories under root up to `depth` levels."""
    try:
        with os.scandir(root) as it:
            for e in it:
                if e.is_dir(follow_symlinks=False) and e.name.lower() not in SKIP:
                    yield e.path
                    if depth > 1:
                        yield from walk_dirs(e.path, depth - 1)
    except (PermissionError, OSError):
        return


def find_dir(name, roots, depth=3):
    k = key(name)
    hits = []
    for r in roots:
        for d in walk_dirs(r, depth):
            if key(os.path.basename(d)) == k:
                hits.append(d)
    return hits


def find_game(name, roots, depth=3, limit=5):
    """Folders (or exe/iso/zip files) that look like the named game."""
    res = []
    for r in roots:
        for d in walk_dirs(r, depth):
            s = score(name, os.path.basename(d))
            if s >= 0.75:
                res.append((s, d))
        try:
            for f in os.scandir(r):
                if f.is_file() and f.name.lower().endswith((".exe", ".msi", ".iso", ".zip", ".rar", ".7z")):
                    s = score(name, f.name)
                    if s >= 0.75:
                        res.append((s, f.path))
        except OSError:
            pass
    res.sort(key=lambda x: (-x[0], len(x[1])))
    return [p for _, p in res[:limit]]


def find_setup_in(folder):
    """Best installer inside a game folder."""
    if os.path.isfile(folder):
        return folder
    cands = []
    for dp, dn, fn in os.walk(folder):
        if dp[len(folder):].count(os.sep) > 3:
            dn[:] = []
        for f in fn:
            fl = f.lower()
            if fl.endswith((".exe", ".msi")):
                pr = 0 if fl in ("setup.exe", "install.exe") else 1 if ("setup" in fl or "install" in fl) else 3
                if any(b in fl for b in ("unins", "redist", "vcredist", "dxsetup", "directx", "crack", "keygen")):
                    pr = 9
                cands.append((pr, len(dp), os.path.join(dp, f)))
    cands.sort()
    return cands[0][2] if cands and cands[0][0] < 9 else None


_DR = {"سی": "C", "دی": "D", "ای": "E", "اف": "F", "جی": "G"}
_STOP = set("نصب نصبش نصبشون کن کنی بکن برام برای من یه یک بازی برنامه نرم افزار فلان جاست هست است هستش اسم نام توی تو داخل در پوشه فولدر درایو و را رو لطفا install game the a please for me my it".split())


def parse_install(text):
    """Pull drive / source folder / game name / destination folder out of a free-form install request."""
    t = norm(text)
    drive = None
    m = re.search(r"(?:درایو|drive)\s*([a-z]|سی|دی|ای|اف|جی)\b|\b([a-z]):", t)
    if m:
        d = m.group(1) or m.group(2)
        drive = _DR.get(d, d.upper()) + ":\\"
    dest = None
    _end = r"(?=\s+و\s|\s+اسم|\s+نام|\s+هست|\s+نصب|\s+install|\s+(?:داخل|توی|تو|در)\s|$)"
    dests = [m.group(1).strip() for m in re.finditer(r"(?:داخل|توی|تو|در|into|in)\s+(?:پوشه|فولدر|folder)\s+(.+?)" + _end, t)]
    src = None
    m = re.search(r"(?:پوشه|فولدر|folder)\s+(.+?)\s+(?:و\s+)?(?:اسم|نام|name)\b", t)
    if m:
        src = m.group(1).strip()
    if src is None:
        m = re.search(r"(?:پوشه|فولدر|folder)\s+(.+?)\s+(?:هست|است|هستش)\b", t)
        src = m.group(1).strip() if m else None
    others = [d for d in dests if d != src]
    dest = others[-1] if others else (dests[-1] if dests and src is None and len(dests) > 1 else None)
    name = None
    m = re.search(r"(?:اسم|نام|name(?: is)?)\s*(?:بازی|برنامه|game)?\s+(.+?)(?:\s+(?:هست|است|هستش|برام|برای|for)\b|\s+و\s+|$)", t)
    if m:
        name = m.group(1).strip()
    if not name:
        m = re.search(r"(?:بازی|game|برنامه)\s+(.+?)\s+(?:فلان|توی|تو|داخل|در|هست|نصب)", t)
        name = m.group(1).strip() if m else None
    if not name:
        words = [w for w in re.sub(r"[a-z]:\\\S*", " ", t).split() if w not in _STOP]
        name = " ".join(words) or None
    if name:
        name = " ".join(w for w in name.split() if w not in _STOP) or name
    return {"drive": drive, "src": src, "name": name, "dest": dest}
