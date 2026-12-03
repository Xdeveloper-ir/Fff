"""Built-in knowledge about Windows itself (and desktop environments): where things are and how to reach them.
Persian phrase -> action. No model needed, so "open the start menu" just works."""
from .textfa import norm

# (phrases, action). action = ("keys", "win+d") | ("open", "shell:...")
SYSTEM_UI = [
    (("استارت منو", "منوی استارت", "منو استارت", "start menu", "منوی شروع", "استارت"), ("keys", "win")),
    (("نوار وظیفه", "تسک بار", "taskbar"), ("keys", "win+t")),
    (("اکشن سنتر", "مرکز اعلان", "نوتیفیکیشن ها", "action center"), ("keys", "win+a")),
    (("جستجوی ویندوز", "سرچ ویندوز", "windows search"), ("keys", "win+s")),
    (("برو دسکتاپ", "نمایش دسکتاپ", "show desktop", "دسکتاپ رو نشون بده", "همه رو کوچیک کن", "مینیمایز همه"), ("keys", "win+d")),
    (("پنجره ران", "run dialog", "باز کردن ران", "ران رو باز کن"), ("keys", "win+r")),
    (("این کامپیوتر", "مای کامپیوتر", "my computer", "this pc"), ("open", "shell:MyComputerFolder")),
    (("سطل زباله", "سطل بازیافت", "recycle bin"), ("open", "shell:RecycleBinFolder")),
    (("قفل کن", "lock screen", "قفل ویندوز"), ("keys", "win+l")),
    (("تسک ویو", "task view", "نمای وظایف", "همه پنجره ها"), ("keys", "win+tab")),
    (("کلیپ بورد", "clipboard history"), ("keys", "win+v")),
    (("اسکرین شات ناحیه", "snip", "اسنیپ"), ("keys", "win+shift+s")),
    (("پنجره بعدی", "سوییچ پنجره", "alt tab", "برنامه بعدی"), ("keys", "alt+tab")),
    (("پنجره رو ببند", "این پنجره رو ببند", "close window", "close this window"), ("keys", "alt+f4")),
    (("بزرگ کن پنجره", "پنجره رو بزرگ کن", "maximize", "تمام صفحه کن پنجره"), ("keys", "win+up")),
    (("پنجره رو کوچیک کن", "مینیمایز", "minimize"), ("keys", "win+down")),
    (("پنجره رو ببر چپ", "snap left"), ("keys", "win+left")),
    (("پنجره رو ببر راست", "snap right"), ("keys", "win+right")),
    (("اکسپلورر", "فایل اکسپلورر", "file explorer"), ("keys", "win+e")),
    (("منوی راست کلیک", "راست کلیک"), ("keys", "shift+f10")),
    (("تغییر زبان", "عوض کردن زبان کیبورد", "switch keyboard language"), ("keys", "alt+shift")),
]

# keys the user may ask for in plain words
KEY_WORDS = [
    (("اینتر", "enter"), "enter"), (("اسکیپ", "escape", "esc"), "esc"), (("تب بزن", "tab"), "tab"),
    (("ذخیره کن", "سیو کن", "save it", "save this"), "ctrl+s"), (("کپی کن", "copy"), "ctrl+c"),
    (("پیست کن", "بچسبون", "بچسبان", "paste"), "ctrl+v"), (("همه رو انتخاب کن", "select all", "سلکت آل"), "ctrl+a"),
    (("کات کن", "cut"), "ctrl+x"), (("برگردون عملیات", "آندو", "undo that"), "ctrl+z"),
    (("تب جدید", "new tab"), "ctrl+t"), (("تب رو ببند", "close tab"), "ctrl+w"), (("رفرش", "refresh", "reload"), "f5"),
    (("تمام صفحه", "fullscreen", "فول اسکرین"), "f11"), (("توی صفحه بگرد", "find in page"), "ctrl+f"),
    (("پرینت", "چاپ کن", "print"), "ctrl+p"), (("بزرگنمایی", "zoom in"), "ctrl+plus"), (("کوچک نمایی", "zoom out"), "ctrl+minus"),
]


def match_system_ui(text):
    t = norm(text)
    best, bl = None, 0
    for phrases, action in SYSTEM_UI:
        for p in phrases:
            p = norm(p)
            if p and p in t and len(p) > bl:
                best, bl = action, len(p)
    return best


def match_key(text):
    t = norm(text)
    for phrases, keys in KEY_WORDS:
        if any(norm(p) in t for p in phrases):
            return keys
    return None
