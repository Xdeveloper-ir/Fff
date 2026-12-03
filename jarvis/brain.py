"""Tiny on-device intent model (char n-gram TF-IDF + nearest neighbours).
Works for Persian + English, trains in milliseconds, and keeps learning from the user."""
import json, math, re, sys
from collections import Counter
from pathlib import Path
from .textfa import norm


def _res(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "data" / name


def grams(s, ns=(2, 3, 4)):
    s = f" {norm(s)} "
    out = []
    for n in ns:
        out += [s[i:i + n] for i in range(max(0, len(s) - n + 1))]
    for w in s.split():
        out.append("w:" + w)
    return out


class IntentModel:
    def __init__(self, memory=None):
        self.rows = []          # (intent, args, counter)
        self.df = Counter()
        self.n = 0
        data = json.loads(_res("intents.json").read_text(encoding="utf-8"))
        for intent, texts in data.items():
            for t in texts:
                self.rows.append([intent, {}, t])
        if memory:
            for t, i, a in memory.phrases():
                self.rows.append([i, a, t])
        self._build()

    def _build(self):
        self.df = Counter()
        vecs = []
        for _, _, t in self.rows:
            c = Counter(grams(t))
            vecs.append(c)
            for g in c:
                self.df[g] += 1
        self.n = len(self.rows)
        self.vecs = []
        for c in vecs:
            self.vecs.append(self._weight(c))

    def _weight(self, c):
        v = {g: (1 + math.log(f)) * math.log((1 + self.n) / (1 + self.df.get(g, 0)) + 1) for g, f in c.items()}
        nrm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {g: x / nrm for g, x in v.items()}

    def learn(self, text, intent, args=None):
        self.rows.append([intent, args or {}, text])
        self._build()

    def neighbors(self, text, k=6):
        """Most similar known phrases (for few-shot prompting and 'did you mean' questions)."""
        q = self._weight(Counter(grams(text)))
        sc = sorted(((sum(w * v.get(g, 0.0) for g, w in q.items()), r[0], r[2], r[1]) for r, v in zip(self.rows, self.vecs)),
                    key=lambda x: -x[0])
        out, seen = [], set()
        for s_, intent, phrase, args in sc:
            if phrase not in seen:
                seen.add(phrase); out.append((phrase, intent, s_, args))
            if len(out) >= k:
                break
        return out

    def predict(self, text, k=5):
        q = self._weight(Counter(grams(text)))
        sc = []
        for (intent, args, _), v in zip(self.rows, self.vecs):
            s = sum(w * v.get(g, 0.0) for g, w in q.items())
            sc.append((s, intent, args))
        sc.sort(key=lambda x: -x[0])
        votes = Counter()
        for s, intent, _ in sc[:k]:
            votes[intent] += s * s
        best = votes.most_common(1)[0][0]
        top = next(s for s, i, _ in sc if i == best)
        args = next((a for s, i, a in sc if i == best and a), {})
        return best, top, args


# ---------- slot extraction ----------
FILLER = set("""اونو اون همون همونو اینو اونم همین رو را را لطفا لطفاً جارویس برنامه نرم افزار برام برای من ما یه یک کن بکن کنی بزن بده بیار
باز وا باز کن بازکن واکن اجرا ببند بستن کیل open launch start run close kill quit exit please the a an my
فولدر پوشه درایو مسیر سایت وب جستجو سرچ search google گوگل کن توی در داخل برو به""".split())

FOLDER_ALIASES = {
    "دسکتاپ": "Desktop", "میزکار": "Desktop", "desktop": "Desktop",
    "دانلود": "Downloads", "دانلودها": "Downloads", "دانلود ها": "Downloads", "downloads": "Downloads",
    "اسناد": "Documents", "داکیومنت": "Documents", "documents": "Documents",
    "عکس": "Pictures", "عکس ها": "Pictures", "تصاویر": "Pictures", "pictures": "Pictures",
    "ویدیو": "Videos", "فیلم": "Videos", "فیلم ها": "Videos", "videos": "Videos",
    "موزیک": "Music", "آهنگ": "Music", "آهنگ ها": "Music", "music": "Music",
}

APP_ALIASES = {
    "کروم": "chrome", "گوگل کروم": "chrome", "chrome": "chrome", "فایرفاکس": "firefox", "اج": "msedge",
    "نوت پد": "notepad", "notepad": "notepad", "ماشین حساب": "calc", "calculator": "calc", "calc": "calc",
    "پینت": "mspaint", "paint": "mspaint", "ورد": "winword", "word": "winword", "اکسل": "excel", "excel": "excel",
    "پاورپوینت": "powerpnt", "cmd": "cmd", "کامند": "cmd", "پاور شل": "powershell", "powershell": "powershell",
    "کنترل پنل": "control", "control panel": "control", "فایل اکسپلورر": "explorer", "explorer": "explorer",
    "تسک منیجر": "taskmgr", "task manager": "taskmgr", "تنظیمات": "ms-settings:", "settings": "ms-settings:",
    "رجیستری": "regedit", "مدیریت دیسک": "diskmgmt.msc", "مدیریت دستگاه": "devmgmt.msc",
    "تلگرام": "telegram", "telegram": "telegram", "استیم": "steam", "steam": "steam", "وی ال سی": "vlc", "vlc": "vlc",
    "فتوشاپ": "photoshop", "photoshop": "photoshop", "واتساپ": "whatsapp", "اسپاتیفای": "spotify",
}

WIN_PATH = re.compile(r"[A-Za-z]:\\[^\"<>|?*\n]*|[A-Za-z]:/[^\"<>|?*\n]*")
DRIVE_FA = re.compile(r"درایو\s*([A-Za-z]|سی|دی|ای|اف|جی)\b|\bdrive\s*([A-Za-z])\b", re.I)
DRIVE_MAP = {"سی": "C", "دی": "D", "ای": "E", "اف": "F", "جی": "G"}


POSIX_PATH = re.compile(r"(?:(?<=\s)|^)(/[^\s\"<>|?*]+)")


def extract_path(text):
    if not sys.platform.startswith("win"):
        m = POSIX_PATH.search(text)
        if m:
            return m.group(1).rstrip(".،")
    m = WIN_PATH.search(text)
    if m:
        return m.group(0).strip().rstrip(".،")
    m = DRIVE_FA.search(text)
    if m:
        d = (m.group(1) or m.group(2)).upper() if (m.group(1) or m.group(2)) else None
        d = DRIVE_MAP.get((m.group(1) or "").strip(), d)
        return f"{d}:\\"
    return None


def extract_target(text):
    """What the user is talking about after removing filler words."""
    t = norm(WIN_PATH.sub(" ", text))
    words = [w for w in t.split() if w not in FILLER]
    return " ".join(words).strip()


def extract_url_or_query(text):
    m = re.search(r"(https?://\S+|[\w\-]+\.(?:com|ir|org|net|io|co)\S*)", text)
    return m.group(1) if m else None


# ---------- rule layer (fast, precise) on top of the learned model ----------
def _pre(text):
    t = norm(text)
    for a, b in (("بازکن", "باز کن"), ("واکن", "وا کن"), ("ببندش", "ببند"), ("بازش", "باز"), ("اجراش", "اجرا")):
        t = t.replace(a, b)
    return t


def has(t, *words):
    return any(re.search(r"(?<![\w])" + re.escape(w) + r"(?![\w])", t) for w in words)


def route(text, model):
    t = _pre(text)
    path = extract_path(text)
    folderish = has(t, "فولدر", "پوشه", "درایو", "folder", "drive", "directory")
    if has(t, "یاد بگیر", "teach", "learn", "یادت باشه", "از این به بعد", "وقتی گفتم", "when i say") and has(t, "یعنی", "means", "mean"):
        return "teach", 1.0, {}
    if has(t, "یاد بگیر", "یادت باشه", "بدون که", "remember", "save") and (path or has(t, "هست", "هستن", "is", "are")) \
            and not has(t, "مراحل", "steps"):
        return "learn_fact", 0.95, {}
    if has(t, "شروع", "start") and has(t, "یاد گرفتن", "ضبط", "recording", "macro", "ماکرو", "یاد بگیر"):
        return "record_macro", 0.95, {}
    if re.search(r"sk-[a-z0-9_\-]{20,}", t) and has(t, "کلید", "key", "api"):
        return "set_api_key", 1.0, {}
    SETTING_VERBS = ("تغییر بده", "عوض کن", "تنظیم کن", "فعال کن", "غیرفعال کن", "روشن کن", "خاموش کن", "حذف کن",
                     "پیدا کن", "ست کن", "change", "turn on", "turn off", "enable", "disable", "set ", "configure", "uninstall",
                     "جای من", "به جای من", "خودت انجام بده", "برو توی", "برو داخل", "برو به", "را", "کن")
    multi = has(t, "بعد", "سپس", "then", "جای من", "خودت") or bool(re.search(r"←|->|>", text))
    controlish = has(t, "کنترل پنل", "control panel", "تنظیمات", "settings", "رجیستری", "مدیریت دستگاه", "device manager", "فایروال",
                     "firewall", "رزولوشن", "resolution", "وای فای", "wifi", "بلوتوث", "پرینتر", "پاور", "آپدیت", "dns", "آی پی", "ip", "نام کامپیوتر", "متغیر محیطی")
    if (multi and (controlish or has(t, "برو", "go"))) or (controlish and has(t, "تغییر", "عوض", "تنظیم", "فعال", "غیرفعال", "روشن",
                                                                              "خاموش", "حذف", "change", "enable", "disable", "set", "uninstall")):
        return "agent", 0.9, {}
    from . import winknow
    words = t.split()
    if t in ("ادامه بده", "ادامه", "continue", "go on", "ادامه بدی") :
        return "continue_", 1.0, {}
    if len(words) <= 3 and has(t, "دوباره", "again", "تکرار", "یه بار دیگه"):
        return "repeat", 1.0, {}
    if winknow.match_system_ui(t) and not has(t, "بنویس", "نصب", "دانلود", "سرچ", "جستجو") and has(t, "باز", "برو", "نشون", "بزن", "کن", "show", "open", "go", "منو"):
        return "system_ui", 0.95, {}
    if has(t, "بنویس", "تایپ کن", "تایپ", "type") and not has(t, "دستور", "کامند", "command", "script", "اسکریپت"):
        return "type_text", 0.9, {}
    if has(t, "سایت") and has(t, "باز", "برو", "open") and has(t, "خوب", "بهترین", "ظاهر", "اولین", "بهتر", "مناسب") and not extract_url_or_query(text):
        return "pick_site", 0.9, {}
    if has(t, "کلیک", "click") or re.search(r"روی .+ (بزن|بزنید)", t):
        return "click_ui", 0.9, {}
    if has(t, "سوییچ", "سوئیچ", "switch") or (has(t, "پنجره") and has(t, "بیار", "جلو")):
        return "focus_app", 0.9, {}
    if has(t, "اسکرول", "scroll") or (has(t, "صفحه") and has(t, "بیا پایین", "برو پایین", "برو بالا", "بیا بالا")):
        return "scroll_page", 0.9, {}
    if len(words) <= 6 and winknow.match_key(t):
        return "press_key", 0.9, {}
    if has(t, "مرتب", "منظم", "دسته بندی", "organize", "sort", "tidy", "خلوت") and (folderish or path or has(t, "فایل", "files", "files")):
        return "organize_folder", 0.95, {}
    if has(t, "نصب", "install", "setup", "ستاپ") and not has(t, "یاد بگیر"):
        return "install_game", 0.95, {}
    if has(t, "تسک منیجر", "task manager", "taskmgr", "مدیریت وظایف"):
        return "open_taskmanager", 0.95, {}
    if has(t, "اسکرین شات", "screenshot", "عکس از صفحه"):
        return "screenshot", 0.95, {}
    if has(t, "دستور", "کامند", "command", "script", "اسکریپت") and has(t, "بنویس", "write", "give", "بده", "بساز", "چی", "چیه"):
        return "write_command", 0.9, {}
    if has(t, "سرچ", "جستجو", "search", "google", "گوگل", "look up", "پیدا کن") or \
            (has(t, "دانلود", "download") and not folderish and not has(t, "ببند", "close")):
        return "web_search", 0.9, {}
    url = extract_url_or_query(text)
    if url and has(t, "باز", "برو", "open", "go"):
        return "open_site", 0.95, {"url": url}
    if has(t, "ببند", "close", "kill", "quit", "exit", "کیل") and not has(t, "اضافی", "unnecessary", "همه", "all"):
        return "close_app", 0.9, {}
    if has(t, "باز", "وا", "اجرا", "open", "launch", "start", "run", "show", "نشون بده", "برو"):
        if folderish or path or any(k in t for k in FOLDER_ALIASES):
            return "open_folder", 0.9, {}
        return "open_app", 0.85, {}
    intent, conf, args = model.predict(text)
    if conf < 0.45:
        return "chat", conf, {}
    return intent, conf, args
