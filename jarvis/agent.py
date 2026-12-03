"""General computer-use agent: look at the screen, decide ONE action, do it, repeat - like a person at the keyboard.
Planner = a strong model through an API key (best), or the local llama-server (weak, simple tasks only)."""
import json, re, time, urllib.request
from . import cmdgen, uia_tools, winutil
from .textfa import norm

SYSTEM = """You operate a Windows 10 PC for the user, exactly like a person using mouse and keyboard.
Every turn you get the GOAL, open windows, and the numbered controls of the active window.
Reply with ONE JSON object and nothing else. Actions:
{"do":"click","i":N}                 click control number N
{"do":"type","text":"...","enter":false}   type into the focused field
{"do":"key","keys":"ctrl+s"}         press keys (enter, tab, win, alt+f4 ...)
{"do":"open","target":"control|appwiz.cpl|ms-settings:display|notepad|C:\\\\path|https://..."}
{"do":"run","cmd":"PowerShell command"}   run a command and see its output
{"do":"scroll","n":-3}               scroll (negative = down)
{"do":"wait","s":2}
{"do":"ask","say":"question for the user"}
{"do":"done","say":"short summary in Persian"}
Prefer "open" with Control Panel / Settings deep links, then click. Never guess: if a control is not listed, scroll or open the right page.
Reply to the user in Persian inside "say"."""


def parse_action(txt):
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


class CloudPlanner:
    def __init__(self, key, model="claude-sonnet-5-5"):
        self.key, self.model = key, model

    def plan(self, goal, state, history, shot=None):
        content = []
        if shot:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": shot}})
        content.append({"type": "text", "text": f"GOAL: {goal}\n\nRECENT ACTIONS:\n" + "\n".join(history[-8:]) + f"\n\nSTATE:\n{state}"})
        body = json.dumps({"model": self.model, "max_tokens": 300, "system": SYSTEM,
                           "messages": [{"role": "user", "content": content}]}).encode()
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", body,
                                     {"x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        out = json.loads(urllib.request.urlopen(req, timeout=60).read())
        return parse_action("".join(b.get("text", "") for b in out["content"]))


class LocalPlanner:
    def __init__(self, chat):
        self.chat = chat

    def plan(self, goal, state, history, shot=None):
        txt = self.chat.reply([], SYSTEM + f"\nGOAL: {goal}\nRECENT:\n" + "\n".join(history[-4:]) + f"\nSTATE:\n{state}\nJSON:")
        return parse_action(txt)


class Agent:
    def __init__(self, say, ask, stop=lambda: False, planner=None):
        self.say, self.ask, self.stop, self.planner = say, ask, stop, planner
        self.hands = uia_tools.Hands()

    def risky_click(self, name):
        n = (name or "").lower()
        return any(w in n for w in uia_tools.DANGER_UI)

    def step(self, a):
        """Execute one action. Returns (observation, finished)."""
        h, do = self.hands, a.get("do")
        if do == "click":
            i = int(a["i"])
            name = h.items[i].window_text() if i < len(h.items) else ""
            if self.risky_click(name) and not self.ask(f"روی «{name}» کلیک کنم؟ ممکن است چیزی حذف یا تغییر کند. (بله/نه)"):
                return "user refused", False
            return f"clicked {h.click_index(i)}", False
        if do == "type":
            h.type_text(a.get("text", ""), a.get("enter", False)); return "typed", False
        if do == "key":
            h.key(a["keys"]); return "pressed " + a["keys"], False
        if do == "open":
            t = a["target"]
            if not uia_tools.open_target(t):
                winutil.launch(t)
            time.sleep(2.5); return "opened " + t, False
        if do == "run":
            cmd = a["cmd"]
            if cmdgen.is_dangerous(cmd) and not self.ask("این دستور خطرناک است:\n" + cmd + "\nاجرا کنم؟ (بله/نه)"):
                return "user refused", False
            return "output: " + winutil.run_ps(cmd)[:600], False
        if do == "scroll":
            h.scroll(a.get("n", -3)); return "scrolled", False
        if do == "wait":
            time.sleep(min(10, float(a.get("s", 2)))); return "waited", False
        if do == "ask":
            ans = self.ask(a.get("say", "؟"), raw=True); return "user said: " + ans, False
        if do == "done":
            self.say(a.get("say", "انجام شد.")); return "done", True
        return "unknown action", False

    def run(self, goal, max_steps=25):
        first = uia_tools.deep_link(goal)
        history = []
        if first:
            uia_tools.open_target(first); time.sleep(2.5)
            self.say(f"ابتدا «{first}» را باز کردم.")
            history.append("opened " + first)
        if not self.planner:
            return self.say("برای کار آزاد روی صفحه، یک مغز قوی‌تر لازم است. بنویس «کلید API را ذخیره کن sk-ant-...» (نیاز به اینترنت) یا مسیر را مرحله‌ای بگو: «برو کنترل پنل ← برنامه‌ها ← …».")
        for n in range(max_steps):
            if self.stop():
                return self.say("متوقف شد.")
            title, lines = self.hands.snapshot()
            state = f"WINDOWS: {self.hands.windows()}\nACTIVE: {title}\nCONTROLS:\n" + "\n".join(lines)
            shot = None
            if len(lines) < 4:
                try:
                    shot = self.hands.screenshot_b64()
                except Exception:
                    pass
            try:
                act = self.planner.plan(goal, state, history, shot)
            except Exception as e:
                return self.say(f"ارتباط با مغز برنامه‌ریز ممکن نشد: {e}")
            if not act:
                history.append("invalid reply"); continue
            try:
                obs, fin = self.step(act)
            except Exception as e:
                obs, fin = f"error: {e}", False
            history.append(json.dumps(act, ensure_ascii=False) + " -> " + obs)
            self.say(f"• {obs[:120]}")
            if fin:
                return
            time.sleep(0.8)
        self.say("به حداکثر مراحل رسیدم؛ اگر کار ناتمام است ادامه‌اش را بگو.")
