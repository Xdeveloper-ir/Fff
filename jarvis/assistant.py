"""The assistant core: understands a sentence and acts on Windows."""
import os, re, threading, time, subprocess, datetime
from pathlib import Path
from . import brain, cmdgen, organizer, webagent, winutil
from .brain import APP_ALIASES, FOLDER_ALIASES, extract_path, extract_target
from .installer_bot import InstallerBot
from .smart import SmartMixin, SMART_METHODS
from . import agent as agent_mod, uia_tools
from .llm import Chat
from .memory import Memory
from .textfa import norm

YES = ("بله", "آره", "اره", "باشه", "اوکی", "ok", "okay", "yes", "yep", "sure", "انجام بده", "بزن", "حتما", "آرع")
NO = ("نه", "نخیر", "نکن", "no", "nope", "cancel", "بیخیال", "لغو")

HELP = ("من جارویسم. این‌ها را بلدم:\n"
        "• باز و بسته کردن برنامه‌ها: «کروم رو باز کن»، «تلگرام رو ببند»\n"
        "• مرتب‌سازی پوشه: «فولدر دانلودها رو مرتب کن» (فقط جابجا می‌کنم؛ با «برگردون» لغو می‌شود)\n"
        "• نصب بازی/برنامه: «فایل ستاپ توی D:\\Games\\GTA هست، نصبش کن»\n"
        "• سرچ و دانلود: «سایت دانلود GTA 4 رو پیدا کن و باز کن»\n"
        "• بهینه‌سازی: «سیستم رو سبک کن»، «تسک منیجر رو باز کن»\n"
        "• دستور بنویس: «یه دستور بنویس که آی‌پی رو نشون بده»\n"
        "• یادگیری: «یاد بگیر فولدر بازی‌هام D:\\Games هست» یا «وقتی گفتم گیم مود یعنی سیستم رو سبک کن»\n"
        "• ضبط مراحل: «شروع کن به یاد گرفتن مراحل» و بعد «تمام»\n"
        "• و گپ روزمره با هر موضوعی!")


class Assistant(SmartMixin):
    def __init__(self, say, state=lambda s: None):
        self.say, self.state = say, state
        self.mem = Memory()
        self.model = brain.IntentModel(self.mem)
        self.chat = Chat()
        self._wait = None  # (event, [answer])
        self.pending_cmd = None
        self.conv = None
        self.stop_flag = False
        self.recorder = None
        self.init_smart()

    # ---------- input ----------
    def submit(self, text, conv):
        self.conv = conv
        if self._wait:
            self._wait[1].append(text); self._wait[0].set(); return
        threading.Thread(target=self._safe, args=(text,), daemon=True).start()

    def _safe(self, text):
        self.state("thinking")
        try:
            self.handle(text)
        except Exception as e:  # noqa
            self.say(f"یک مشکل پیش آمد: {e}")
        finally:
            self.state("idle")

    def ask(self, question, timeout=300, raw=False):
        ev, box = threading.Event(), []
        self._wait = (ev, box)
        self.say(question)
        ev.wait(timeout)
        self._wait = None
        if raw:
            return box[0].strip() if box else ""
        a = norm(box[0]) if box else ""
        return any(a.startswith(y) or a == y for y in map(norm, YES)) and not any(a.startswith(n) for n in map(norm, NO))

    # ---------- dispatcher ----------
    def handle(self, text):
        if self.recorder and norm(text) in ("تمام", "پایان", "stop", "done", "تموم"):
            return self.stop_record()
        t = norm(text)
        if brain.has(t, "برگردون", "undo", "لغو مرتب") and "مرتب" in t or t in ("برگردون", "undo"):
            n = organizer.undo(); return self.say(f"{n} فایل به جای قبلی برگشت." if n else "چیزی برای برگرداندن نیست.")
        intent, conf, args = brain.route(text, self.model)
        fn = getattr(self, "do_" + intent, None)
        if intent == "alias":
            return self.handle(args.get("run", ""))
        if fn is None:
            return self.do_chat(text)
        if 0.45 <= conf < 0.7 and not args:
            if not self.ask(f"منظورت «{self.label(intent)}» بود؟ (بله/نه)"):
                return self.say("باشه. دقیق‌تر بگو یا بنویس «یاد بگیر وقتی گفتم … یعنی …» تا یاد بگیرم.")
            self.model.learn(text, intent); self.mem.add_phrase(text, intent)
        return fn(text)

    @staticmethod
    def label(i):
        return {"open_app": "باز کردن برنامه", "close_app": "بستن برنامه", "organize_folder": "مرتب کردن پوشه",
                "optimize_pc": "بهینه‌سازی سیستم", "web_search": "جستجو در وب", "clean_temp": "پاکسازی"}.get(i, i)

    # ---------- helpers ----------
    def resolve_folder(self, text):
        p = extract_path(text)
        if p:
            return p
        t = norm(text)
        facts = self.mem.facts()
        for k, v in facts.items():
            if k.startswith("folder:") and k[7:] in t:
                return v
        for k, v in FOLDER_ALIASES.items():
            if k in t:
                return str(winutil.home() / v)
        return None

    # ---------- skills ----------
    def do_greeting(self, text):
        h = datetime.datetime.now().hour
        g = "صبح بخیر" if h < 12 else "ظهر بخیر" if h < 17 else "عصر بخیر" if h < 20 else "شب بخیر"
        self.say(f"{g}! جارویس اینجاست. چه کاری برات انجام بدم؟")

    def do_thanks(self, text):
        self.say("خواهش می‌کنم! هر وقت چیزی خواستی بگو.")

    def do_help(self, text):
        self.say(HELP)

    def do_chat(self, text):
        hist = self.mem.msgs(self.conv, 12) if self.conv else []
        self.say(self.chat.reply(hist, text))

    def do_time_date(self, text):
        n = datetime.datetime.now()
        try:
            import jdatetime
            j = jdatetime.datetime.fromgregorian(datetime=n)
            self.say(f"ساعت {n:%H:%M} است، تاریخ {j:%Y/%m/%d}.")
        except Exception:
            self.say(f"ساعت {n:%H:%M} است، تاریخ {n:%Y-%m-%d}.")

    def do_open_app(self, text):
        name = extract_target(text)
        if not name:
            return self.say("کدام برنامه را باز کنم؟")
        key = next((v for k, v in APP_ALIASES.items() if k in norm(name)), None) or name
        target = winutil.find_app(key, self.mem.apps())
        if not target:
            return self.say(f"برنامه «{name}» را پیدا نکردم. مسیر فایل exe را برایم بنویس تا یاد بگیرم.")
        winutil.launch(target)
        self.say(f"«{name}» باز شد.")

    def do_close_app(self, text):
        import psutil
        name = extract_target(text)
        key = next((v for k, v in APP_ALIASES.items() if k in norm(name)), None) or name
        key = key.lower().replace(".exe", "")
        n = 0
        for p in psutil.process_iter(["name"]):
            nm = (p.info["name"] or "").lower()
            if key and key in nm and nm not in winutil.PROTECTED:
                try:
                    p.terminate(); n += 1
                except Exception:
                    pass
        self.say(f"«{name}» بسته شد ({n} پردازش)." if n else f"برنامه‌ای با نام «{name}» در حال اجرا نبود.")

    def do_open_folder(self, text):
        p = self.resolve_folder(text)
        if not p:
            return self.say("مسیر را نشناختم. بگو «یاد بگیر فولدر بازی‌هام D:\\Games هست» تا برای همیشه یاد بگیرم.")
        if not os.path.exists(p):
            return self.say(f"مسیر «{p}» وجود ندارد.")
        winutil.launch(p); self.say("باز شد.")

    def do_open_site(self, text):
        u = brain.extract_url_or_query(text)
        if not u:
            return self.say("آدرس سایت را نفهمیدم.")
        webagent.open_url(u if u.startswith("http") else "https://" + u); self.say("سایت باز شد.")

    def do_open_taskmanager(self, text):
        winutil.launch("taskmgr"); self.say("تسک منیجر باز شد.")

    def do_organize_folder(self, text):
        p = self.resolve_folder(text)
        if not p:
            return self.say("کدام پوشه را مرتب کنم؟ مسیرش را بگو، مثلاً «فولدر D:\\Games را مرتب کن».")
        if not self.ask(f"فایل‌های «{p}» را بر اساس نوع در زیرپوشه‌ها مرتب کنم؟ (چیزی پاک نمی‌شود) بله/نه"):
            return self.say("لغو شد.")
        counts, err = organizer.organize(p)
        if err:
            return self.say(err)
        if not counts:
            return self.say("پوشه از قبل مرتب بود.")
        self.say("مرتب شد: " + "، ".join(f"{k} {v}" for k, v in counts.items()) + ". اگر خواستی بگو «برگردون».")

    def do_optimize_pc(self, text):
        free0, total, _ = winutil.ram_info()
        rows = winutil.heavy_processes()
        if rows:
            lst = "\n".join(f"• {n} — {mb:.0f}MB" for mb, n, _ in rows[:8])
            if self.ask(f"این برنامه‌ها بیشترین رم را می‌گیرند:\n{lst}\nهمه را ببندم؟ (بله/نه)"):
                import psutil
                for _, _, pid in rows:
                    try:
                        psutil.Process(pid).terminate()
                    except Exception:
                        pass
                time.sleep(1.5)
        winutil.trim_working_sets()
        freed = winutil.clean_temp()
        free1, _, pct = winutil.ram_info()
        self.say(f"انجام شد. رم آزاد: {free0:.0f}MB ← {free1:.0f}MB از {total:.0f}MB. {freed:.0f}MB فایل موقت پاک شد.")

    def do_clean_temp(self, text):
        mb = winutil.clean_temp(); winutil.empty_recycle_bin()
        self.say(f"{mb:.0f}MB فایل موقت پاک و سطل بازیافت خالی شد.")

    def do_sys_info(self, text):
        import psutil
        free, total, pct = winutil.ram_info()
        d = psutil.disk_usage(os.path.abspath(os.sep))
        b = psutil.sensors_battery()
        s = f"پردازنده {psutil.cpu_percent(interval=0.5):.0f}٪ مصرف، رم {free:.0f}MB آزاد از {total:.0f}MB، دیسک اصلی {d.free / 2**30:.0f}GB آزاد."
        if b:
            s += f" باتری {b.percent:.0f}٪."
        self.say(s)

    def do_volume(self, text):
        import pyautogui
        t = norm(text)
        if brain.has(t, "کم", "down", "پایین"):
            key = "volumedown"
        elif brain.has(t, "قطع", "mute", "بی صدا"):
            key = "volumemute"
        else:
            key = "volumeup"
        for _ in range(1 if key == "volumemute" else 5):
            pyautogui.press(key)
        self.say("انجام شد.")

    def do_screenshot(self, text):
        import pyautogui
        d = winutil.home() / "Pictures"; d.mkdir(exist_ok=True)
        f = d / f"jarvis_{datetime.datetime.now():%Y%m%d_%H%M%S}.png"
        pyautogui.screenshot(str(f)); self.say(f"اسکرین‌شات ذخیره شد: {f}")

    def do_power(self, text):
        t = norm(text)
        what = "restart" if brain.has(t, "ریستارت", "restart") else "lock" if brain.has(t, "قفل", "lock") else \
            "sleep" if brain.has(t, "بخوابون", "sleep") else "shutdown"
        if what != "lock" and not self.ask("مطمئنی؟ همه برنامه‌ها بسته می‌شوند. (بله/نه)"):
            return self.say("لغو شد.")
        cmd = {"restart": "shutdown /r /t 5", "shutdown": "shutdown /s /t 5", "lock": "rundll32 user32.dll,LockWorkStation",
               "sleep": "rundll32 powrprof.dll,SetSuspendState 0,1,0"}[what]
        self.say("باشه."); winutil.run_cmd(cmd)

    # ----- learning -----
    def do_learn_fact(self, text):
        p = extract_path(text)
        if not p:
            return self.say("مسیر را کامل بنویس (مثلاً D:\\Games) تا یاد بگیرم.")
        t = norm(re.sub(winutil_path_re, " ", text))
        name = " ".join(w for w in t.split() if w not in brain.FILLER and w not in
                        ("یاد", "بگیر", "یادت", "باشه", "که", "هست", "هستن", "بدون", "remember", "that", "is", "in", "are", "save"))
        name = name or "پیش‌فرض"
        self.mem.set_fact("folder:" + name, p)
        self.say(f"یاد گرفتم: «{name}» در {p} است. از این به بعد فقط اسمش را بگو.")

    def do_teach(self, text):
        m = re.split(r"\bیعنی\b|\bmeans?\b", text, maxsplit=1)
        if len(m) < 2:
            return self.say("بگو: «وقتی گفتم X یعنی Y».")
        trig = re.sub(r"^.*?(وقتی\s+گفتم|when i say|teach:?|یاد بگیر)\s*", "", m[0], flags=re.I).strip(" «»\"'")
        action = m[1].strip(" «»\"'")
        if not trig or not action:
            return self.say("متوجه نشدم؛ بگو: «وقتی گفتم گیم مود یعنی سیستم رو سبک کن».")
        self.model.learn(trig, "alias", {"run": action}); self.mem.add_phrase(trig, "alias", {"run": action})
        self.say(f"یاد گرفتم! از این به بعد «{trig}» یعنی «{action}».")

    def do_list_macros(self, text):
        facts = {k[7:]: v for k, v in self.mem.facts().items() if k.startswith("folder:")}
        ms = self.mem.macros()
        s = "چیزهایی که یاد گرفته‌ام:\n" + ("\n".join(f"• پوشه «{k}»: {v}" for k, v in facts.items()) or "• هنوز پوشه‌ای نیست")
        s += "\n" + ("• ماکروها: " + "، ".join(ms) if ms else "• هنوز ماکرویی ضبط نشده")
        self.say(s)

    def do_record_macro(self, text):
        try:
            from pynput import mouse, keyboard
        except Exception:
            return self.say("ضبط مراحل روی این سیستم فعال نیست.")
        steps = []
        def click(x, y, b, pressed):
            if pressed:
                name = ""
                try:
                    from pywinauto import Desktop
                    name = Desktop(backend="uia").from_point(int(x), int(y)).window_text()
                except Exception:
                    pass
                steps.append({"t": "click", "x": int(x), "y": int(y), "name": name})
        ml = mouse.Listener(on_click=click); ml.start()
        self.recorder = (ml, steps)
        self.say("شروع به یاد گرفتن کردم. مراحل را انجام بده؛ وقتی تمام شد بنویس «تمام».")

    def stop_record(self):
        ml, steps = self.recorder; ml.stop(); self.recorder = None
        name = f"macro{len(self.mem.macros()) + 1}"
        self.mem.save_macro(name, steps)
        self.say(f"{len(steps)} مرحله ضبط شد و با نام «{name}» ذخیره شد. بگو «ماکروی {name} را اجرا کن».")

    def do_run_macro(self, text):
        names = self.mem.macros()
        m = re.search(r"macro\d+", norm(text))
        name = m.group(0) if m else (names[-1] if names else None)
        steps = self.mem.get_macro(name) if name else None
        if not steps:
            return self.say("ماکرویی پیدا نکردم.")
        import pyautogui
        from pywinauto import Desktop
        for s in steps:
            done = False
            if s.get("name"):
                try:
                    Desktop(backend="uia").window(active_only=True).child_window(title=s["name"]).click_input(); done = True
                except Exception:
                    pass
            if not done:
                pyautogui.click(s["x"], s["y"])
            time.sleep(1)
        self.say("ماکرو اجرا شد.")

    # ----- commands -----
    def do_write_command(self, text):
        code, desc = cmdgen.write(text)
        if not code and self.chat.available:
            code = self.chat.reply([], "فقط یک دستور PowerShell بنویس بدون توضیح برای: " + text).strip("`\n ")
            desc = "دستور پیشنهادی"
        if not code:
            return self.say("این دستور را در کتابخانه‌ام ندارم. دقیق‌تر بگو چه کاری مدنظرته؟")
        self.pending_cmd = code
        self.say(f"{desc}:\n```\n{code}\n```\nبگو «اجرا کن» تا همین الان اجرا کنم.")

    def do_run_command(self, text):
        m = re.search(r"(?:اجرا کن|بزن|run|execute)\s+(.+)$", text, re.I | re.S)
        cmd = (m.group(1).strip() if m and len(m.group(1)) > 2 else None) or self.pending_cmd
        if not cmd:
            return self.say("چه دستوری را اجرا کنم؟")
        if cmdgen.is_dangerous(cmd) and not self.ask("این دستور می‌تواند اطلاعات را پاک کند. مطمئنی؟ (بله/نه)"):
            return self.say("لغو شد.")
        out = winutil.run_ps(cmd)
        self.say("نتیجه:\n```\n" + (out[:1500] or "(خروجی خالی)") + "\n```")

    # ----- general computer use -----
    def do_set_api_key(self, text):
        m = re.search(r"(sk-[A-Za-z0-9_\-]{20,})", text)
        if not m:
            return self.say("کلید را کامل بنویس (با sk- شروع می‌شود).")
        self.mem.set_fact("cloud_api_key", m.group(1))
        self.say("کلید ذخیره شد. از این به بعد برای کارهای آزاد روی ویندوز از مغز قوی‌تر (آنلاین) استفاده می‌کنم؛ دستورهای ساده همچنان آفلاین‌اند.")

    def do_agent(self, text):
        key = self.mem.get_fact("cloud_api_key")
        planner = agent_mod.CloudPlanner(key) if key else (agent_mod.LocalPlanner(self.chat) if self.chat.available else None)
        ag = agent_mod.Agent(self.say, self.ask, lambda: self.stop_flag, planner)
        # fully offline path: explicit "A > B > C" navigation
        parts = [p.strip() for p in re.split(r"←|->|>|،|\bو بعد\b|\bبعد\b|\bسپس\b|\bthen\b", text) if p.strip()]
        link = uia_tools.deep_link(text)
        if not planner:
            if link:
                uia_tools.open_target(link); self.say(f"«{link}» را باز کردم.")
                labels = [p for p in parts[1:] if len(p) > 1]
                if labels:
                    ag.hands.navigate(labels, self.say)
                return
            return ag.run(text)
        ag.run(text)

    # ----- web & install -----
    def do_web_search(self, text):
        q = extract_target(text)
        q = re.sub(r"\b(دانلود|download)\b", "download", q) if "game" in q.lower() or "بازی" in q else q
        self.say(f"دارم «{q}» را جستجو می‌کنم…")
        try:
            res = webagent.search(q + (" free download pc" if "download" in q else ""))
        except Exception:
            res = []
        best = webagent.rank(res, q) if res else None
        if not best:
            webagent.open_url("https://www.google.com/search?q=" + q.replace(" ", "+"))
            return self.say("نتیجه را در مرورگر باز کردم.")
        webagent.open_url(best[1])
        self.say(f"بهترین سایت: {best[0]}\n{best[1]}")
        if brain.has(norm(text), "دانلود", "download"):
            hit = webagent.click_text(["download", "دانلود"])
            self.say(f"روی «{hit}» کلیک کردم. بعد از اتمام دانلود بگو «نصبش کن»." if hit else
                     "دکمه دانلود را خودکار پیدا نکردم؛ صفحه باز است، تو بزن و بعد بگو «نصبش کن».")

    def ask_raw(self, question, timeout=300):
        ev, box = threading.Event(), []
        self._wait = (ev, box)
        self.say(question)
        ev.wait(timeout)
        self._wait = None
        return box[0].strip() if box else ""

    def choose(self, title, options):
        if len(options) == 1:
            return options[0]
        lst = "\n".join(f"{i + 1}) {o}" for i, o in enumerate(options))
        a = norm(self.ask_raw(f"{title}\n{lst}\nشماره‌اش را بگو."))
        m = re.search(r"\d+", a)
        i = int(m.group(0)) - 1 if m else -1
        return options[i] if 0 <= i < len(options) else None

    def do_install_game(self, text):
        from . import gamefind as gf
        req = gf.parse_install(text)
        name = req["name"] or norm(self.ask_raw("اسم بازی یا برنامه چیه؟"))
        if not name:
            return self.say("اسم بازی را نفهمیدم.")
        facts = self.mem.facts()
        roots = [req["drive"]] if req["drive"] else gf.drives()
        # where to look: the folder the user named, a path in the sentence, or what Jarvis already knows
        search_roots = []
        path = extract_path(text)
        if path and os.path.exists(path) and not path.endswith(":\\"):
            search_roots.append(path)
        if req["src"]:
            found = gf.find_dir(req["src"], roots)
            if not found:
                self.say(f"پوشه «{req['src']}» را پیدا نکردم؛ در کل درایوها دنبال بازی می‌گردم.")
            search_roots += found
        known = facts.get("game:" + norm(name))
        if known and os.path.exists(known):
            search_roots.insert(0, os.path.dirname(known))
        for k in ("setup_root", "folder:ستاپ", "folder:ستاپ ها", "folder:بازی ها", "folder:game file"):
            if facts.get(k) and os.path.isdir(facts[k]):
                search_roots.append(facts[k])
        self.say(f"دنبال «{name}» می‌گردم…")
        cands = gf.find_game(name, search_roots, depth=2) if search_roots else []
        if not cands:
            cands = gf.find_game(name, roots, depth=3)
        if not cands:
            cands = gf.find_game(name, [str(winutil.home() / "Downloads"), str(winutil.home() / "Desktop")], depth=2)
        if not cands:
            return self.say(f"«{name}» را پیدا نکردم. مسیر دقیق فولدر یا فایل ستاپ را بنویس (مثلاً D:\\Game File\\Halo 2).")
        pick = self.choose("چند مورد پیدا کردم:", cands)
        if not pick:
            return self.say("لغو شد.")
        setup = gf.find_setup_in(pick)
        if not setup:
            return self.say(f"داخل «{pick}» فایل ستاپ (setup.exe) نبود. اگر ایمیج یا زیپ است، اول Extract کن یا مسیر ستاپ را بگو.")
        # where to install
        dest = None
        if req["dest"]:
            hits = gf.find_dir(req["dest"], roots) or gf.find_dir(req["dest"], gf.drives())
            if hits:
                dest = hits[0] if len(hits) == 1 else self.choose("پوشه مقصد کدام است؟", hits)
            else:
                base = (req["drive"] or os.path.splitdrive(setup)[0] + "\\")
                new_dir = os.path.join(base, req["dest"])
                if self.ask(f"پوشه «{req['dest']}» وجود ندارد. در {base} بسازمش؟ (بله/نه)"):
                    os.makedirs(new_dir, exist_ok=True); dest = new_dir
        if not dest:
            dest = facts.get("install_dir")
            if dest and not os.path.isdir(dest):
                dest = None
        if not dest:
            ans = self.ask_raw("بازی‌ها را کجا نصب کنم؟ مسیر یا اسم پوشه را بگو (مثلاً D:\\Games).")
            p2 = extract_path(ans)
            dest = p2 if p2 else (gf.find_dir(ans, gf.drives()) or [None])[0]
            if dest and not os.path.isdir(dest) and p2:
                os.makedirs(dest, exist_ok=True)
        if not dest:
            return self.say("پوشه مقصد را پیدا نکردم؛ مسیر کامل را بگو.")
        if not self.ask(f"بازی: {name}\nستاپ: {setup}\nمقصد نصب: {dest}\nشروع کنم؟ (بله/نه)"):
            return self.say("لغو شد.")
        # learn
        self.mem.set_fact("install_dir", dest); self.mem.set_fact("folder:games", dest)
        self.mem.set_fact("game:" + norm(name), pick)
        parent = os.path.dirname(pick.rstrip("\\/"))
        if req["src"] and parent:
            self.mem.set_fact("setup_root", parent)
        bot = InstallerBot(self.say, lambda: self.stop_flag, install_dir=dest, game_name=re.sub(r"[^\w\- ]", "", name).title())
        self.installing = True
        try:
            ok = bot.run(setup)
        finally:
            self.installing = False
        if bot.clicked:
            self.mem.save_macro("install:" + os.path.basename(setup), [{"t": "btn", "name": c} for c in bot.clicked])
        self.say(f"نصب «{name}» انجام شد. از این به بعد پوشه نصب پیش‌فرضم {dest} است؛ برای بازی بعدی فقط اسمش را بگو."
                 if ok else "نصب کامل نشد؛ اگر لازم است بگو دوباره ادامه بدهم.")


winutil_path_re = brain.WIN_PATH


# the thinking layer overrides the first-generation versions
for _n in SMART_METHODS + [m for m in dir(SmartMixin) if m.startswith('do_')]:
    setattr(Assistant, _n, getattr(SmartMixin, _n))
