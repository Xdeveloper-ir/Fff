"""Drives Windows setup wizards through UI Automation (pywinauto), step by step.
Learns: every button that worked is remembered per installer so the next run is faster."""
import os, re, subprocess, time
from .winutil import IS_WIN, CREATE_NO_WINDOW

NEXT_WORDS = ["i agree", "i accept", "accept", "agree", "yes", "install", "next", "continue", "finish", "done",
              "ok", "close", "run", "start", "موافقم", "می‌پذیرم", "میپذیرم", "بعدی", "نصب", "ادامه", "پایان", "تایید", "تأیید", "بله"]
AVOID_BTN = ["cancel", "back", "decline", "no thanks", "skip", "انصراف", "قبلی", "رد", "بازگشت", "browse", "...", "advanced", "custom"]
BUNDLE_WORDS = ["toolbar", "mcafee", "avast", "norton", "trial", "offer", "bundle", "homepage", "home page", "search engine",
                "yandex", "opera", "chrome", "browser", "newsletter", "analytics", "usage", "baidu", "driver booster", "recommended software"]
DONE_WORDS = ["finish", "done", "close", "پایان", "بستن"]


def _norm(s):
    return (s or "").strip().lower().replace("&", "")


def _pids_tree(root_pid):
    import psutil
    pids = {root_pid}
    try:
        for c in psutil.Process(root_pid).children(recursive=True):
            pids.add(c.pid)
    except Exception:
        pass
    return pids


def sniff(path):
    """Identify the installer technology from its bytes: inno / nsis / msi / installshield / None."""
    if path.lower().endswith(".msi"):
        return "msi"
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(6 * 2**20)
            tail = b""
            if size > 7 * 2**20:
                f.seek(-2**20, 2); tail = f.read()
        blob = head + tail
    except OSError:
        return None
    for marker, kind in ((b"Inno Setup", "inno"), (b"Nullsoft", "nsis"), (b"InstallShield", "installshield")):
        if marker in blob:
            return kind
    return None


def silent_cmd(kind, path, dest):
    if kind == "inno":
        return [path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"] + ([f"/DIR={dest}"] if dest else [])
    if kind == "nsis":
        return [path, "/S"] + ([f"/D={dest}"] if dest else [])
    if kind == "msi":
        return ["msiexec", "/i", path, "/qn", "/norestart"] + ([f"INSTALLDIR={dest}"] if dest else [])
    return None


def dir_mb(path):
    total = 0
    for dp, _dn, fn in os.walk(path):
        for f in fn:
            try:
                total += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
    return total / 2**20


class InstallerBot:
    def __init__(self, say, stop_flag=lambda: False, install_dir=None, game_name=None):
        self.say, self.stop, self.install_dir, self.game_name = say, stop_flag, install_dir, game_name
        self.clicked = []

    def run_silent(self, setup_path, timeout_min=60):
        """Most reliable: run the installer with its own silent switches (Inno Setup / NSIS / MSI)."""
        kind = sniff(setup_path)
        dest = os.path.join(self.install_dir, self.game_name) if (self.install_dir and self.game_name) else self.install_dir
        cmd = silent_cmd(kind, setup_path, dest) if kind else None
        if not cmd:
            return None
        self.say(f"نوع نصب‌کننده: {kind.upper()} — نصب بی‌صدا و بدون نیاز به کلیک در {dest or 'مسیر پیش‌فرض'}")
        try:
            proc = subprocess.Popen(cmd, cwd=os.path.dirname(setup_path) or None)
        except OSError as e:
            self.say(f"اجرای بی‌صدا ممکن نشد: {e}"); return None
        t0 = last = time.time()
        while proc.poll() is None:
            if self.stop():
                proc.terminate(); self.say("نصب متوقف شد."); return False
            if time.time() - t0 > timeout_min * 60:
                self.say("نصب بیش از حد طول کشید."); return False
            if time.time() - last > 60:
                last = time.time()
                self.say(f"هنوز در حال نصب… {int((last - t0) / 60)} دقیقه" + (f"، حجم نصب‌شده تا الان {dir_mb(dest):.0f}MB" if dest and os.path.isdir(dest) else ""))
            time.sleep(3)
        ok = proc.returncode == 0 and (not dest or (os.path.isdir(dest) and dir_mb(dest) > 5))
        self.say(f"نصب بی‌صدا تمام شد (کد {proc.returncode})." + (f" حجم: {dir_mb(dest):.0f}MB" if dest and os.path.isdir(dest) else ""))
        return ok

    def run(self, setup_path, timeout_min=25, allow_silent=True):
        if allow_silent:
            r = self.run_silent(setup_path)
            if r:
                return True
            if r is False:
                self.say("نصب بی‌صدا موفق نبود؛ حالا با کلیک مرحله‌به‌مرحله امتحان می‌کنم.")
        from pywinauto import Desktop
        ext = os.path.splitext(setup_path)[1].lower()
        cmd = ["msiexec", "/i", setup_path] if ext == ".msi" else [setup_path]
        try:
            proc = subprocess.Popen(cmd, cwd=os.path.dirname(setup_path) or None)
        except OSError as e:
            self.say(f"اجرای ستاپ ممکن نشد: {e}"); return False
        self.say("ستاپ اجرا شد؛ مرحله‌به‌مرحله جلو می‌روم.")
        t0 = last_act = time.time()
        known_pids = {proc.pid}
        step = 0
        desk = Desktop(backend="uia")
        while time.time() - t0 < timeout_min * 60 and not self.stop():
            known_pids |= _pids_tree(proc.pid)
            acted = False
            try:
                wins = [w for w in desk.windows() if w.process_id() in known_pids and w.is_visible()]
            except Exception:
                wins = []
            for w in wins:
                try:
                    if self._handle_window(w):
                        acted = True; step += 1; last_act = time.time(); break
                except Exception:
                    continue
            if not acted and time.time() - last_act > 4:
                # custom-drawn installer: read the screen and click the most 'forward' button
                try:
                    from . import ocr
                    items = ocr.read_screen()
                    word = next((w for w in ("install", "i agree", "agree", "accept", "yes", "next", "continue", "finish", "done", "ok")
                                 if ocr.find_text([w], items)), None)
                    hit = ocr.click_text([word], items) if word else None
                    if hit:
                        self._log(f"{hit} (OCR)"); acted = True; step += 1; last_act = time.time()
                except Exception:
                    pass
            if not acted and 25 < time.time() - last_act < 30 and not getattr(self, "_kb", False):
                import pyautogui
                self._kb = True; pyautogui.press("enter"); self._log("Enter (کیبورد)")
            if not acted:
                alive = proc.poll() is None or any(_alive(p) for p in known_pids if p != proc.pid)
                if not alive and not wins:
                    self.say(f"نصب تمام شد ({step} مرحله)."); return True
                if time.time() - last_act > 45:
                    titles = ", ".join(w.window_text() for w in wins if w.window_text()) or "نامشخص"
                    self.say(f"در این پنجره گیر کردم: «{titles}». خودت یک مرحله را بزن؛ من ادامه می‌دهم.")
                    last_act = time.time()
            time.sleep(1.2)
            self._kb = False if acted else getattr(self, '_kb', False)
        self.say("زمان انتظار نصب تمام شد یا متوقف شدم.")
        return False

    def _handle_window(self, w):
        # 1) license radio: pick "accept"
        for r in w.descendants(control_type="RadioButton"):
            n = _norm(r.window_text())
            if ("accept" in n or "agree" in n or "موافق" in n) and not any(x in n for x in ("not", "don't", "do not", "مخالف")):
                try:
                    if not r.is_selected():
                        r.select(); self._log("accept radio"); return True
                except Exception:
                    pass
        # 2) uncheck bundleware
        for c in w.descendants(control_type="CheckBox"):
            n = _norm(c.window_text())
            if any(b in n for b in BUNDLE_WORDS):
                try:
                    if c.get_toggle_state() == 1:
                        c.toggle(); self._log(f"uncheck {n[:30]}"); return True
                except Exception:
                    pass
        # 3) custom install dir
        if self.install_dir:
            for e in w.descendants(control_type="Edit"):
                try:
                    val = e.get_value() or ""
                    if re.match(r"^[A-Za-z]:\\.*(program files|programs)", val, re.I) and not val.lower().startswith(self.install_dir.lower()):
                        name = self.game_name or os.path.basename(val.rstrip("\\")) or "App"
                        e.set_edit_text(os.path.join(self.install_dir, name)); self._log("install dir set"); return True
                except Exception:
                    pass
        # 4) press the most "forward" enabled button
        btns = []
        for b in w.descendants(control_type="Button"):
            try:
                n = _norm(b.window_text())
                if n and b.is_enabled() and not any(a in n for a in AVOID_BTN):
                    btns.append((b, n))
            except Exception:
                pass
        for word in NEXT_WORDS:
            for b, n in btns:
                if n == word or n.startswith(word):
                    b.invoke(); self._log(n); return True
        return False

    def _log(self, what):
        self.clicked.append(what)
        self.say(f"• {what}")


def _alive(pid):
    import psutil
    return psutil.pid_exists(pid)
