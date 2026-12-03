import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from jarvis import brain
m = brain.IntentModel()
CASES = {"کروم رو باز کن": "open_app", "تلگرام رو ببند": "close_app", "فولدر دانلود رو مرتب کن": "organize_folder",
         "سیستم رو سبک کن": "optimize_pc", "این بازی رو نصب کن": "install_game", "تسک منیجر رو باز کن": "open_taskmanager",
         "سایت دانلود جی تی ای ۴ رو پیدا کن": "web_search", "سلام": "greeting", "open chrome": "open_app",
         "یه دستور بنویس که آی پی رو نشون بده": "write_command", "ساعت چنده": "time_date"}
bad = [(q, brain.route(q, m)[0]) for q, e in CASES.items() if brain.route(q, m)[0] != e]
assert not bad, bad
print("brain ok")

from jarvis import gamefind as gf
r = gf.parse_install("یه بازی داخل درایو D و پوشه game file و اسم بازی هلو ۲ هست برام داخل پوشه games نصب کن")
assert r == {"drive": "D:\\", "src": "game file", "name": "هلو 2", "dest": "games"}, r
assert gf.score("هلو 2", "Halo 2") >= 0.9 and gf.score("هلو 2", "Halo CE") == 0
assert gf.score("گیرز اف وار", "Gears of War") >= 0.9
assert brain.route("یه بازی داخل درایو D و پوشه game file و اسم بازی هلو ۲ هست برام داخل پوشه games نصب کن", m)[0] == "install_game"
print("gamefind ok")

from jarvis import uia_tools
assert brain.route("رزولوشن صفحه رو عوض کن", m)[0] == "agent"
assert uia_tools.deep_link("سیستم رو سبک کن") is None
assert uia_tools.deep_link("برو کنترل پنل و برنامه ها رو حذف کن") == "appwiz.cpl"
print("agent routing ok")
