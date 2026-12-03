"""Searches the web, picks the best site, opens it in the browser and clicks download-like links."""
import re, shutil, subprocess, time, urllib.parse, urllib.request, html
from .winutil import IS_WIN, CREATE_NO_WINDOW

GOOD = ["softonic", "filehippo", "github.com", "gog.com", "store.steampowered", "ocean-of-games", "fitgirl", "igg-games",
        "uptodown", "majorgeeks", "ninite", "cnet", "sourceforge", "microsoft.com", "chocolatey", "gamedownloadsite", "digiato",
        "p30download", "downloadha", "soft98", "bazisoft", "gamefa", "asangame", "parsgamer"]
BAD = ["youtube.com", "facebook.com", "pinterest", "quora", "reddit.com", "wikipedia", "instagram", "twitter.com", "x.com"]


def search(query, n=8):
    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    page = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
    out = []
    for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S):
        link, title = html.unescape(m.group(1)), re.sub("<.*?>", "", html.unescape(m.group(2)))
        mm = re.search(r"uddg=([^&]+)", link)
        if mm:
            link = urllib.parse.unquote(mm.group(1))
        if link.startswith("http"):
            out.append((title.strip(), link))
        if len(out) >= n:
            break
    return out


def rank(results, query):
    q = set(re.findall(r"\w+", query.lower()))
    best, score = None, -1
    for title, link in results:
        s = 0
        low = (title + " " + link).lower()
        s += sum(2 for w in q if w in low)
        s += 4 if any(g in low for g in GOOD) else 0
        s -= 8 if any(b in low for b in BAD) else 0
        s += 1 if link.startswith("https") else -2
        if s > score:
            best, score = (title, link), s
    return best


def browser_exe():
    for n in ("chrome", "msedge", "firefox", "brave", "opera"):
        w = shutil.which(n)
        if w:
            return w
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Mozilla Firefox\firefox.exe"):
        import os
        if os.path.exists(p):
            return p
    return None


def open_url(url):
    exe = browser_exe()
    if exe and IS_WIN:
        extra = ["--force-renderer-accessibility"] if "firefox" not in exe.lower() else []
        subprocess.Popen([exe, *extra, url], creationflags=CREATE_NO_WINDOW)
    else:
        import webbrowser
        webbrowser.open(url)


def click_text(words, timeout=25):
    """Find a link/button in the foreground browser whose text contains any of `words` and click it."""
    if not IS_WIN:
        return None
    from pywinauto import Desktop
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            win = Desktop(backend="uia").window(active_only=True)
            for ct in ("Hyperlink", "Button"):
                for c in win.descendants(control_type=ct):
                    n = (c.window_text() or "").lower()
                    if n and any(w in n for w in words) and "ad" not in n.split():
                        c.invoke(); return c.window_text()
        except Exception:
            pass
        time.sleep(2)
    return None
