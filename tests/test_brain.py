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
