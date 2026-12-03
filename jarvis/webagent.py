"""Searches the web (several engines, so a blocked one does not matter), picks the best site, opens it in the
browser the user asked for, and can click download-like buttons (UIA first, OCR second)."""
import base64, html, os, re, shutil, subprocess, urllib.parse, urllib.request
from . import gamefind, winutil
from .textfa import norm
from .winutil import IS_WIN, CREATE_NO_WINDOW

GOOD = ["softonic", "filehippo", "github.com", "gog.com", "store.steampowered", "ocean-of-games", "fitgirl", "dodi", "igg-games",
        "uptodown", "majorgeeks", "ninite", "cnet", "sourceforge", "microsoft.com", "chocolatey", "gamedownloadsite", "digiato",
        "p30download", "downloadha", "soft98", "bazisoft", "gamefa", "asangame", "parsgamer", "pcgamestorrents", "repack", "mediafire"]
BAD = ["youtube.com", "facebook.com", "pinterest", "quora", "reddit.com", "wikipedia", "instagram", "twitter.com", "x.com",
       "bing.com", "google.com", "duckduckgo", "aparat.com", "amazon.", "ebay.", "tiktok"]
BROWSERS = {"فایرفاکس": "firefox", "فایرفکس": "firefox", "firefox": "firefox", "کروم": "chrome", "chrome": "chrome",
            "اج": "msedge", "edge": "msedge", "مایکروسافت اج": "msedge", "اپرا": "opera", "opera": "opera", "بریو": "brave", "brave": "brave"}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/115.0", "Accept-Language": "en-US,en;q=0.8"}
NOISE = ["از سایت به ظاهر خوب", "یک سایت به ظاهر خوب", "یه سایت به ظاهر خوب", "سایت به ظاهر خوب", "به ظاهر خوب", "یه سایت خوب", "یک سایت خوب",
         "سایت خوب", "بهترین سایت", "یه سایت", "یک سایت", "از سایت", "توی گوگل", "تو گوگل", "در گوگل", "داخل مرورگر", "توی مرورگر",
         "باز کن", "بازکن", "وا کن", "برام", "برای من", "بیار", "پیدا کن", "سرچ کن", "جستجو کن", "جستجو", "سرچ", "رو", "را", "لطفا"]


def detect_browser(text):
    t = norm(text)
    for fa, name in sorted(BROWSERS.items(), key=lambda x: -len(x[0])):
        if re.search(r"(?<![\w])" + re.escape(norm(fa)) + r"(?![\w])", t):
            return name
    return None


def clean_query(text):
    t = " " + norm(text) + " "
    for fa in BROWSERS:
        t = re.sub(r"(?<![\w])" + re.escape(norm(fa)) + r"(?![\w])", " ", t)
    for n in sorted(NOISE, key=len, reverse=True):
        t = t.replace(" " + norm(n) + " ", " ")
    t = re.sub(r"\s+", " ", t).strip()
    t = gamefind.expand_game(t)
    return t.replace("دانلود", "download").strip()


def _get(url, timeout=12):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read().decode("utf-8", "replace")


def _unwrap(link):
    link = html.unescape(link)
    m = re.search(r"[?&]u=a1([A-Za-z0-9_\-]+)", link)       # bing redirect
    if m:
        b = m.group(1); b += "=" * (-len(b) % 4)
        try:
            return base64.urlsafe_b64decode(b).decode()
        except Exception:
            pass
    m = re.search(r"uddg=([^&]+)", link) or re.search(r"[?&]q=(https?[^&]+)", link)  # ddg / google redirect
    return urllib.parse.unquote(m.group(1)) if m else link


def _parse(page, pattern):
    out = []
    for m in re.finditer(pattern, page, re.S):
        link, title = _unwrap(m.group(1)), re.sub(r"<.*?>", "", html.unescape(m.group(2))).strip()
        if link.startswith("http") and title and not any(l == link for _, l in out):
            out.append((title, link))
    return out


ENGINES = [
    ("bing", "https://www.bing.com/search?setlang=en&mkt=en-US&q={q}", r'<li class="b_algo".*?<h2><a[^>]*href="([^"]+)"[^>]*>(.*?)</a>'),
    ("ddg", "https://html.duckduckgo.com/html/?q={q}", r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>'),
    ("google", "https://www.google.com/search?hl=en&gbv=1&q={q}", r'<a href="(/url\?q=https?[^"]+)"[^>]*>(.*?)</a>'),
]


def search(query, n=12):
    """Ask every engine and merge, so one engine's bad day does not matter. Engines used: search.last_engine."""
    merged, used = [], []
    for name, tpl, pat in ENGINES:
        try:
            res = _parse(_get(tpl.format(q=urllib.parse.quote(query))), pat)
            res = [(t, ("https://www.google.com" + l) if l.startswith("/") else l) for t, l in res]
            if res:
                used.append(name)
                for item in res[:6]:
                    if all(item[1].split("?")[0] != m[1].split("?")[0] for m in merged):
                        merged.append(item)
        except Exception:
            continue
    search.last_engine = "+".join(used) or None
    return merged[:n]


search.last_engine = None


def rank(results, query, skip=()):
    """Pick the most relevant, trustworthy-looking result. Query words must actually appear in title/URL."""
    q = set(re.findall(r"\w+", query.lower())) - {"download", "pc", "free", "for", "game", "setup"}
    best, score = None, -99
    for title, link in results:
        if link in skip:
            continue
        low = (title + " " + link).lower()
        hits = sum(1 for w in q if w in low)
        s = hits * 4
        if q and hits == 0:
            s -= 12                                   # irrelevant (e.g. a generic download page)
        if q and hits == len(q):
            s += 4
        s += 3 if any(g in low for g in GOOD) and hits else 0
        s -= 8 if any(b in low for b in BAD) else 0
        s += 1 if link.startswith("https") else -2
        s += 2 if "download" in low else 0
        s -= 3 if "?" in link and "msockid" in link else 0
        if s > score:
            best, score = (title, link), s
    return best


def relevance(title_url, query):
    q = set(re.findall(r"\w+", query.lower())) - {"download", "pc", "free", "for", "game", "setup"}
    low = title_url.lower()
    return sum(1 for w in q if w in low), len(q)


def browser_exe(name=None):
    names = [name] if name else ["chrome", "msedge", "firefox", "brave", "opera", "chromium", "google-chrome"]
    for n in names:
        w = shutil.which(n) or (winutil.find_app(n) if n else None)
        if w and os.path.exists(str(w).split(" --")[0]):
            return w
    if IS_WIN:
        pf = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")]
        rel = {"firefox": r"Mozilla Firefox\firefox.exe", "chrome": r"Google\Chrome\Application\chrome.exe",
               "msedge": r"Microsoft\Edge\Application\msedge.exe", "opera": r"Opera\launcher.exe", "brave": r"BraveSoftware\Brave-Browser\Application\brave.exe"}
        for n in names:
            for base in pf:
                p = os.path.join(base, rel.get(n, ""))
                if rel.get(n) and os.path.exists(p):
                    return p
    return None


def open_url(url, browser=None):
    """Open url in the requested browser (falls back to the default one). Returns the browser name used."""
    exe = browser_exe(browser) if browser else None
    if exe:
        extra = ["--force-renderer-accessibility"] if "firefox" not in str(exe).lower() else []
        subprocess.Popen([exe, *extra, url], creationflags=CREATE_NO_WINDOW,
                         **({} if IS_WIN else dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)))
        return browser
    winutil.launch(url)
    return None


def click_text(words, timeout=25):
    """Click a link/button saying `words`: UI Automation first, then OCR of the screen."""
    from .uia_tools import Hands
    h = Hands()
    hit = h.click_name(words[0], timeout=timeout // 2)
    for w in words[1:]:
        if hit:
            break
        hit = h.click_name(w, timeout=3)
    if hit:
        return hit
    try:
        from . import ocr
        return ocr.click_text(words)
    except Exception:
        return None
