"""The 'thinking' layer: conversation context, multi-step commands, a planner that uses the local model with
retrieved examples, clarification questions, result verification and fallbacks."""
import json, os, re, time
from . import brain, uia_tools, webagent, winknow, winutil
from .brain import extract_target
from .textfa import norm

SPLIT = re.compile(r"(?<=کن)\s+و\s+|(?<=بزن)\s+و\s+|(?<=بده)\s+و\s+|(?<=ببند)\s+و\s+|(?<=بیار)\s+و\s+|(?<=باز)\s+و\s+|"
                   r"\s+سپس\s+|\s+بعد از آن\s+|\s+بعدش\s+|\s+بعد\s+|\s+و بعد\s+|\s+and then\s+|\s+then\s+", re.I)
PRONOUNS = {"اونو", "اون", "همون", "همونو", "اینو", "این", "همین", "اونم", "it", "that", "this", ""}
SKILLS = ["open_app", "close_app", "open_folder", "organize_folder", "install_game", "web_search", "pick_site", "open_site", "system_ui",
          "type_text", "click_ui", "press_key", "focus_app", "scroll_page", "sys_info", "optimize_pc", "clean_temp", "run_command",
          "write_command", "agent", "chat", "ask"]
SCHEMA = {"type": "object", "properties": {
    "steps": {"type": "array", "maxItems": 5, "items": {"type": "object", "properties": {
        "skill": {"type": "string", "enum": SKILLS}, "args": {"type": "object"}}, "required": ["skill", "args"]}},
    "say": {"type": "string"}}, "required": ["steps", "say"]}
PLAN_SYSTEM = (
    "You are the planner of Jarvis, an assistant that controls a Windows PC. Turn the user's request into steps.\n"
    "Skills and their args: open_app{app} close_app{app} open_folder{path} organize_folder{path} install_game{text} "
    "web_search{query,browser} pick_site{} open_site{url} system_ui{what} type_text{text} click_ui{label} press_key{keys} "
    "focus_app{app} scroll_page{dir} sys_info{} optimize_pc{} clean_temp{} run_command{cmd} write_command{task} agent{goal} "
    "chat{reply} ask{question}.\n"
    "Examples:\n"
    "Request: کروم رو باز کن و دانلود فیفا رو سرچ کن\n"
    "{\"steps\":[{\"skill\":\"open_app\",\"args\":{\"app\":\"chrome\"}},{\"skill\":\"web_search\",\"args\":{\"query\":\"download fifa\"}}],\"say\":\"باشه\"}\n"
    "Request: رم رو آزاد کن\n"
    "{\"steps\":[{\"skill\":\"optimize_pc\",\"args\":{}}],\"say\":\"در حال بهینه‌سازی\"}\n"
    "Request: امروز چه خبره؟\n"
    "{\"steps\":[{\"skill\":\"chat\",\"args\":{\"reply\":\"من به اینترنت خبری وصل نیستم ولی کمکت می‌کنم\"}}],\"say\":\"\"}")


def normalize_plan(plan):
    """Accept sloppy model output: steps may be strings or dicts; unknown skills are dropped."""
    steps = []
    for st in (plan or {}).get("steps", []) if isinstance(plan, dict) else []:
        if isinstance(st, str):
            st = {"skill": st, "args": {}}
        if isinstance(st, dict) and st.get("skill") in SKILLS:
            a = st.get("args")
            steps.append({"skill": st["skill"], "args": a if isinstance(a, dict) else {}})
    return steps


class SmartMixin:
    def init_smart(self):
        self.ctx = {"last_app": None, "last_folder": None, "results": [], "opened": [], "browser": None, "last_text": None,
                    "last_site": None}
        self.hands = uia_tools.Hands()
        self.installing = False

    # ---------- multi-step ----------
    def split_clauses(self, text):
        parts = [p.strip(" ،,.") for p in SPLIT.split(text) if p and p.strip(" ،,.")]
        return parts if len(parts) > 1 else [text]

    def handle(self, text):
        if self.recorder and norm(text) in ("تمام", "پایان", "stop", "done", "تموم"):
            return self.stop_record()
        clauses = self.split_clauses(text)
        if len(clauses) > 1:
            self.say("باشه، " + str(len(clauses)) + " کار را پشت سر هم انجام می‌دهم.")
        for c in clauses:
            if self.stop_flag:
                break
            self.handle_one(c)
        self.ctx["last_text"] = text

    # ---------- the thinking pipeline for one clause ----------
    def handle_one(self, text):
        t = norm(text)
        if brain.has(t, "برگردون", "undo", "لغو مرتب") and "مرتب" in t:
            from . import organizer
            n = organizer.undo(); return self.say(f"{n} فایل به جای قبلی برگشت." if n else "چیزی برای برگرداندن نیست.")
        intent, conf, args = brain.route(text, self.model)
        if intent == "alias":
            return self.handle(args.get("run", ""))
        # not understood -> think
        looks_cmd = bool(re.search(r"(کن|بزن|بده|بیار|برو|بذار|بساز|ببین|بگو|بنویس|باز|ببند|نصب|پیدا|\\b(open|close|install|find|make|show|go|set|turn)\\b)", t))
        if intent == "chat" and looks_cmd:
            return self.think(text)
        fn = getattr(self, "do_" + intent, None)
        if fn is None:
            return self.think(text) if looks_cmd else self.do_chat(text)
        if 0.45 <= conf < 0.7 and not args:
            return self.clarify(text, intent)
        self.ctx["last_intent"] = intent
        self.ctx["last_cmd"] = text
        return fn(text)

    def clarify(self, text, intent):
        """Not sure: show what I think the user meant and learn from the answer."""
        near = self.model.neighbors(text, 12)
        opts = []
        for _, i, sc, _a in near:
            if i not in opts and getattr(self, "do_" + i, None) and i not in ("chat", "greeting", "thanks"):
                opts.append(i)
            if len(opts) == 3:
                break
        if not opts:
            return self.do_chat(text)
        labels = [self.label(i) for i in opts] + ["هیچ‌کدام"]
        pick = self.choose(f"مطمئن نیستم منظورت چیست. کدام؟ («{text}»)", labels)
        if not pick or pick == "هیچ‌کدام":
            return self.think(text, skip_clarify=True)
        intent = opts[labels.index(pick)]
        self.model.learn(text, intent); self.mem.add_phrase(text, intent)   # learn from the correction
        self.say("یاد گرفتم.")
        return getattr(self, "do_" + intent)(text)

    def think(self, text, skip_clarify=False):
        """Plan with the local model (retrieved examples as few-shot), else online agent, else ask."""
        facts = {k: v for k, v in self.mem.facts().items() if not k.startswith("cloud")}
        if self.chat.available:
            ex = "\n".join(f"- \"{p}\" => {i}" for p, i, _s, _a in self.model.neighbors(text, 6))
            ctx = json.dumps({k: v for k, v in self.ctx.items() if v and k in ("last_app", "last_folder", "browser")}, ensure_ascii=False)
            user = f"Similar known requests:\n{ex}\nKnown facts: {json.dumps(facts, ensure_ascii=False)[:500]}\nContext: {ctx}\nRequest: {text}"
            self.say("دارم فکر می‌کنم…")
            plan = self.chat.json(PLAN_SYSTEM, user, schema=SCHEMA)
            steps = normalize_plan(plan)
            if steps:
                if plan.get("say"):
                    self.say(plan["say"])
                for st in steps[:5]:
                    if self.stop_flag:
                        break
                    self.run_step(st["skill"], st["args"], text)
                return
        if self.mem.get_fact("cloud_api_key"):
            return self.do_agent(text)
        if not skip_clarify:
            return self.clarify(text, "chat")
        self.say("هنوز این را بلد نیستم. اگر بگویی «یاد بگیر وقتی گفتم … یعنی …» همین لحظه یاد می‌گیرم.")

    def run_step(self, skill, a, original):
        g = lambda *k: next((str(a[x]) for x in k if a.get(x)), "")
        if skill == "chat":
            return self.say(g("reply") or "باشه.")
        if skill == "ask":
            return self.say(g("question"))
        m = {"open_app": lambda: self.do_open_app(g("app") + " رو باز کن"), "close_app": lambda: self.do_close_app(g("app") + " رو ببند"),
             "open_folder": lambda: self.do_open_folder("فولدر " + g("path") + " رو باز کن"),
             "organize_folder": lambda: self.do_organize_folder("پوشه " + g("path") + " رو مرتب کن"),
             "install_game": lambda: self.do_install_game(g("text") or original),
             "web_search": lambda: self.do_web_search((g("browser") + " " if g("browser") else "") + g("query")),
             "pick_site": lambda: self.do_pick_site(original), "open_site": lambda: self.do_open_site("open " + g("url")),
             "system_ui": lambda: self.do_system_ui(g("what") + " رو باز کن"), "type_text": lambda: self.do_type_text("بنویس " + g("text")),
             "click_ui": lambda: self.do_click_ui("روی " + g("label") + " کلیک کن"), "press_key": lambda: (self.hands.key(g("keys")), self.say("انجام شد.")),
             "focus_app": lambda: self.do_focus_app("سوییچ کن به " + g("app")), "scroll_page": lambda: self.do_scroll_page(g("dir") or "پایین"),
             "sys_info": lambda: self.do_sys_info(original), "optimize_pc": lambda: self.do_optimize_pc(original),
             "clean_temp": lambda: self.do_clean_temp(original), "run_command": lambda: self.do_run_command("اجرا کن " + g("cmd")),
             "write_command": lambda: self.do_write_command(g("task") or original), "agent": lambda: self.do_agent(g("goal") or original)}
        if skill in m:
            return m[skill]()
        self.say(f"مرحله‌ی «{skill}» را نمی‌شناسم.")

    # ---------- skills ----------
    def do_continue_(self, text):
        self.say("دارم ادامه می‌دهم؛ کار هنوز در جریان است." if self.installing else "کار نیمه‌تمامی ندارم. چه کاری انجام بدهم؟")

    def do_repeat(self, text):
        last = self.ctx.get("last_cmd")
        return self.handle(last) if last else self.say("دستور قبلی‌ای ندارم.")

    def do_system_ui(self, text):
        act = winknow.match_system_ui(text)
        if not act:
            return self.say("این بخش ویندوز را نمی‌شناسم؛ بگو «یاد بگیر …».")
        kind, val = act
        if kind == "keys":
            self.hands.key(val)
        else:
            winutil.launch(val)
        self.say("انجام شد.")

    def do_type_text(self, text):
        m = re.search(r"[«\"“](.+?)[»\"”]", text) or re.search(r"(?:بنویس|تایپ کن|type|write)\s*[:：]?\s*(.+)$", text, re.I) \
            or re.search(r"^(.+?)\s*(?:رو|را)\s*(?:بنویس|تایپ کن)", text)
        content = m.group(1).strip() if m else None
        if not content:
            return self.say("چه چیزی را بنویسم؟")
        content = re.sub(r"^(?:توی|در|داخل)\s+\S+\s+", "", content) if False else content
        self.hands.type_text(content); self.say("نوشتم.")

    def do_click_ui(self, text):
        m = re.search(r"روی\s+(.+?)\s+(?:کلیک|بزن)", text) or re.search(r"click(?: on)?\s+(.+)$", text, re.I) or re.search(r"(?:کلیک)\s+(.+)$", text)
        label = (m.group(1) if m else extract_target(text)).strip(" «»\"'")
        if not label:
            return self.say("روی چه چیزی کلیک کنم؟")
        hit = self.hands.click_name(label, timeout=4)
        if not hit:
            try:
                from . import ocr
                hit = ocr.click_text([label])
            except Exception:
                hit = None
        self.say(f"روی «{hit}» کلیک کردم." if hit else f"«{label}» را روی صفحه ندیدم.")

    def do_press_key(self, text):
        k = winknow.match_key(text)
        self.hands.key(k); self.say(f"{k} زده شد.")

    def do_focus_app(self, text):
        name = extract_target(re.sub(r"سوییچ کن|سوئیچ کن|switch to|پنجره|بیار جلو|بیار", " ", text))
        hit = self.hands.focus(name) if name else None
        self.say(f"«{hit}» آمد جلو." if hit else f"پنجره‌ای با نام «{name}» پیدا نکردم.")

    def do_scroll_page(self, text):
        down = not brain.has(norm(text), "بالا", "up")
        self.hands.scroll(-5 if down else 5); self.say("انجام شد.")

    # ---------- open app, with verification and a 'search like a human' fallback ----------
    def do_open_app(self, text):
        name = extract_target(text)
        if name in PRONOUNS:
            name = self.ctx.get("last_app") or ""
        if not name:
            return self.say("کدام برنامه را باز کنم؟")
        key = next((v for k, v in brain.APP_ALIASES.items() if k in norm(name)), None) or name
        target = winutil.find_app(key, self.mem.apps())
        if target:
            winutil.launch(target)
        else:
            self.say(f"«{name}» را در لیست برنامه‌ها پیدا نکردم؛ مثل آدم از جستجوی ویندوز باز می‌کنم.")
            self.hands.key("win"); time.sleep(1.2); self.hands.type_text(key if key.isascii() else name); time.sleep(1.5)
            self.hands.key("enter")
        self.ctx["last_app"] = name
        ok = self.wait_for_app(key, 8)
        self.say(f"«{name}» باز شد." if ok else f"دستور باز کردن «{name}» را دادم ولی هنوز پنجره‌اش را ندیدم؛ اگر باز نشد مسیرش را بگو تا یاد بگیرم.")

    def wait_for_app(self, key, secs):
        import psutil
        k = key.lower().replace(".exe", "").split()[0] if key else ""
        t0 = time.time()
        while time.time() - t0 < secs:
            if any(k in (p.info["name"] or "").lower() for p in psutil.process_iter(["name"])):
                return True
            if any(k in w.lower() for w in self.hands.windows()):
                return True
            time.sleep(0.7)
        return False

    def do_close_app(self, text):
        import psutil
        name = extract_target(text)
        if name in PRONOUNS:
            name = self.ctx.get("last_app") or ""
        key = next((v for k, v in brain.APP_ALIASES.items() if k in norm(name)), None) or name
        key = key.lower().replace(".exe", "")
        if not key:
            return self.say("کدام برنامه را ببندم؟")
        cands = [k.split()[0] for k in winutil.LINUX_ALIAS.get(key, [])] if not winutil.IS_WIN else []
        procs = []
        for p in psutil.process_iter(["name"]):
            nm = (p.info["name"] or "").lower()
            if (key in nm or any(c in nm for c in cands)) and nm not in winutil.PROTECTED:
                try:
                    p.terminate(); procs.append(p)
                except Exception:
                    pass
        _gone, alive = psutil.wait_procs(procs, timeout=3)
        for p in alive:
            try:
                p.kill()
            except Exception:
                pass
        n = len(procs)
        self.say(f"«{name}» بسته شد ({n} پردازش)." if n else f"برنامه‌ای با نام «{name}» در حال اجرا نبود.")

    # ---------- web: search -> choose -> open in the requested browser ----------
    def do_web_search(self, text):
        browser = webagent.detect_browser(text) or self.ctx.get("browser")
        if browser:
            self.ctx["browser"] = browser
        q = webagent.clean_query(text)
        if not q:
            return self.say("چه چیزی را جستجو کنم؟")
        if "download" in q and "pc" not in q:
            q += " pc"
        self.say(f"دارم «{q}» را جستجو می‌کنم…")
        res = webagent.search(q)
        self.ctx["results"], self.ctx["last_query"], self.ctx["opened"] = res, q, []
        best = webagent.rank(res, q) if res else None
        if best and webagent.relevance(best[0] + " " + best[1], q)[0] == 0 and webagent.relevance("", q)[1] > 0:
            best = None   # nothing relevant: better to show the real results page than a random site
        if not best:
            webagent.open_url("https://www.google.com/search?q=" + q.replace(" ", "+"), browser)
            return self.say("جستجوگرها از اینجا جواب ندادند؛ صفحه‌ی نتایج گوگل را در مرورگر باز کردم.")
        self.open_result(best, browser)
        wants_click = brain.has(norm(text), "کلیک", "بزن") and brain.has(norm(text), "دانلود", "download")
        if wants_click:
            time.sleep(7)
            hit = webagent.click_text(["download", "دانلود"])
            self.say(f"روی «{hit}» کلیک کردم." if hit else "دکمه‌ی دانلود را روی صفحه ندیدم.")

    def open_result(self, best, browser):
        used = webagent.open_url(best[1], browser)
        self.ctx["opened"].append(best[1]); self.ctx["last_site"] = best[1]
        self.say(f"سایت انتخابی ({webagent.search.last_engine or 'گوگل'}): {best[0]}\n{best[1]}" + (f"\nدر {used} باز شد." if used else ""))

    def do_pick_site(self, text):
        res = self.ctx.get("results")
        if not res:
            return self.say("هنوز چیزی جستجو نکرده‌ام. بگو «دانلود … را جستجو کن».")
        if self.ctx.get("opened"):
            return self.say("همان سایت انتخاب‌شده را قبلاً باز کرده‌ام: " + self.ctx["opened"][-1])
        best = webagent.rank(res, self.ctx.get("last_query", ""), skip=self.ctx["opened"])
        self.open_result(best, self.ctx.get("browser")) if best else self.say("سایت دیگری پیدا نکردم.")


SMART_METHODS = ["handle", "handle_one", "do_open_app", "do_close_app", "do_web_search"]
