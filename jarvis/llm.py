"""Optional chat brain: a small GGUF model served by llama.cpp's llama-server (CPU). Falls back to canned replies."""
import json, os, random, subprocess, sys, time, urllib.request
from pathlib import Path
from .memory import data_dir
from .winutil import CREATE_NO_WINDOW

SYSTEM = ("تو «جارویس» هستی، یک دستیار صمیمی و باهوش که فارسی روان و دوستانه حرف می‌زند. "
          "کوتاه و خودمانی جواب بده (حداکثر سه جمله). اگر کاربر انگلیسی نوشت، انگلیسی جواب بده.")

JOKES = ["به برنامه‌نویس می‌گن برو یه نون بخر، اگه تخم‌مرغ داشتن، ده‌تا بیار. ده‌تا نون می‌خره، چون تخم‌مرغ داشتن!",
         "کامپیوتر من اینقدر کنده که وقتی بهش میگم بپر، اول یه ساعت لود می‌کنه!",
         "چرا برنامه‌نویس‌ها تاریکی دوست دارن؟ چون نور باگ‌ها رو جذب می‌کنه!"]
SMALL = {
    "name": "من جارویسم، دستیار شخصی تو روی همین سیستم. هر کاری از ویندوز بخوای برات انجام می‌دم.",
    "how": "من عالی‌ام! آماده‌ام هر کاری بگی انجام بدم. تو چطوری؟",
}


class Chat:
    def __init__(self):
        d = data_dir()
        self.dir = Path(os.environ.get("JARVIS_HOME", Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent))
        self.server = None
        self.port = 8765
        self.model = None
        for root in (d / "models", self.dir / "models"):
            if root.exists():
                g = list(root.glob("*.gguf"))
                if g:
                    self.model = g[0]
                    self.exe = next(iter(list(root.glob("llama-server.exe")) + list(root.rglob("llama-server.exe"))), None)
                    break

    @property
    def available(self):
        return bool(self.model and getattr(self, "exe", None))

    def start(self):
        if not self.available or self.server:
            return self.available
        try:
            self.server = subprocess.Popen(
                [str(self.exe), "-m", str(self.model), "--port", str(self.port), "-c", "1536", "-t", "3", "--no-webui",
                 "-ngl", "0"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
            for _ in range(60):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=1); return True
                except Exception:
                    time.sleep(1)
        except Exception:
            pass
        return False

    def stop(self):
        if self.server:
            self.server.terminate(); self.server = None

    def reply(self, history, user):
        if self.available and self.start():
            msgs = [{"role": "system", "content": SYSTEM}]
            for role, text in history[-8:]:
                msgs.append({"role": "assistant" if role == "jarvis" else "user", "content": text})
            msgs.append({"role": "user", "content": user})
            body = json.dumps({"messages": msgs, "max_tokens": 160, "temperature": 0.7}).encode()
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/chat/completions", body,
                                             {"Content-Type": "application/json"})
                out = json.loads(urllib.request.urlopen(req, timeout=120).read())
                return out["choices"][0]["message"]["content"].strip()
            except Exception:
                pass
        return self.canned(user)

    def canned(self, user):
        u = user.lower()
        if "جوک" in u or "joke" in u:
            return random.choice(JOKES)
        if "اسم" in u or "name" in u:
            return SMALL["name"]
        if "خوب" in u or "حال" in u or "how are" in u:
            return SMALL["how"]
        return ("برای گپ آزاد، «بسته چت» را نصب کن تا مغز زبانی کامل فعال شود؛ ولی هر دستوری درباره سیستم داشتی "
                "همین الان انجام می‌دم. بگو «راهنما» تا ببینی چه کارهایی بلدم.")
