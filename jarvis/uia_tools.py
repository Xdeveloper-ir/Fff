"""General 'hands' for Jarvis: look at any window, click/type/scroll/press keys, open Control Panel & Settings pages."""
import base64, io, os, re, subprocess, time
from .winutil import IS_WIN, CREATE_NO_WINDOW, run_ps
from .textfa import norm

# Persian phrase -> (what to open). Works fully offline and needs no model.
DEEP_LINKS = [
    (("حذف برنامه", "نصب و حذف", "uninstall", "برنامه ها", "نصب برنامه", "برنامه ها و ویژگی", "programs and features"), "appwiz.cpl"),
    (("آداپتور", "اتصالات شبکه", "network connections", "تنظیمات کارت شبکه", "ip ثابت", "dns"), "ncpa.cpl"),
    (("مشخصات سیستم", "نام کامپیوتر", "متغیر محیطی", "environment variable", "system properties", "پیشرفته سیستم"), "sysdm.cpl"),
    (("مدیریت دستگاه", "device manager", "درایور"), "devmgmt.msc"),
    (("گزینه های انرژی", "power options", "برق", "پاور پلن", "power plan"), "powercfg.cpl"),
    (("ماوس", "mouse"), "main.cpl"),
    (("تنظیمات صدا", "sound settings", "اسپیکر", "میکروفون"), "mmsys.cpl"),
    (("فایروال", "firewall"), "firewall.cpl"),
    (("مدیریت دیسک", "disk management", "پارتیشن"), "diskmgmt.msc"),
    (("سرویس ها", "services"), "services.msc"),
    (("رویدادها", "event viewer"), "eventvwr.msc"),
    (("مدیریت کامپیوتر", "computer management"), "compmgmt.msc"),
    (("زمان بندی", "task scheduler"), "taskschd.msc"),
    (("رجیستری", "registry"), "regedit"),
    (("نمایشگر", "رزولوشن", "display", "resolution", "روشنایی"), "ms-settings:display"),
    (("پس زمینه", "والپیپر", "wallpaper", "تم ", "personalization"), "ms-settings:personalization"),
    (("بلوتوث", "bluetooth"), "ms-settings:bluetooth"),
    (("وای فای", "wifi", "wi-fi"), "ms-settings:network-wifi"),
    (("آپدیت", "update"), "ms-settings:windowsupdate"),
    (("زبان", "کیبورد", "language", "keyboard"), "ms-settings:regionlanguage"),
    (("تاریخ و ساعت", "date and time", "منطقه زمانی"), "ms-settings:dateandtime"),
    (("حساب کاربری", "user account", "پسورد", "رمز ورود"), "ms-settings:signinoptions"),
    (("فضای ذخیره", "storage"), "ms-settings:storagesense"),
    (("برنامه های پیش فرض", "default apps"), "ms-settings:defaultapps"),
    (("پرینتر", "printer", "چاپگر"), "ms-settings:printers"),
    (("حالت پرواز", "airplane"), "ms-settings:network-airplanemode"),
    (("نوتیفیکیشن", "اعلان", "notification"), "ms-settings:notifications"),
    (("کنترل پنل", "control panel"), "control"),
    (("تنظیمات", "settings"), "ms-settings:"),
]

# Persian UI words -> English labels as they appear on an English Windows
LABELS = {"برنامه ها": "Programs", "حذف": "Uninstall", "نصب": "Install", "شبکه": "Network", "اینترنت": "Internet",
          "صدا": "Sound", "نمایشگر": "Display", "سیستم": "System", "تنظیمات": "Settings", "کنترل پنل": "Control Panel",
          "ذخیره": "Save", "تایید": "OK", "تأیید": "OK", "اعمال": "Apply", "لغو": "Cancel", "بعدی": "Next",
          "پیشرفته": "Advanced", "ویژگی ها": "Properties", "خصوصیات": "Properties", "دستگاه ها": "Devices",
          "حساب ها": "Accounts", "به روزرسانی": "Update", "امنیت": "Security", "شخصی سازی": "Personalization",
          "برنامه ها و ویژگی ها": "Apps & features", "فایل": "File", "ویرایش": "Edit", "نمایش": "View", "ابزار": "Tools"}

DANGER_UI = ("delete", "remove", "uninstall", "format", "erase", "reset", "wipe", "clear all", "حذف", "پاک", "فرمت", "بازنشانی")
CONTROL_TYPES = ("Button", "MenuItem", "Hyperlink", "ListItem", "TabItem", "CheckBox", "RadioButton", "Edit", "ComboBox",
                 "TreeItem", "DataItem", "SplitButton", "Text")


def deep_link(text):
    t = " " + norm(text) + " "
    best, blen, generic = None, 0, None
    for keys, target in DEEP_LINKS:
        for k in keys:
            k = norm(k).strip()
            if k and f" {k} " in t.replace("ی ", "ی ") or (k and len(k) > 4 and k in t):
                if target in ("control", "ms-settings:"):
                    generic = generic or target
                elif len(k) > blen:
                    best, blen = target, len(k)
    return best or generic


def open_target(target):
    if not IS_WIN:
        return False
    if target.endswith(".cpl"):
        subprocess.Popen(["control", target], creationflags=CREATE_NO_WINDOW)
    elif target.endswith(".msc") or target in ("regedit", "control"):
        subprocess.Popen(["cmd", "/c", "start", "", target], creationflags=CREATE_NO_WINDOW)
    else:
        subprocess.Popen(["cmd", "/c", "start", "", target], creationflags=CREATE_NO_WINDOW)
    return True


class Hands:
    def __init__(self):
        self.items = []          # cached UIA elements of the active window
        self.last_title = ""

    # ----- eyes -----
    def windows(self):
        if not IS_WIN:
            return []
        from pywinauto import Desktop
        out = []
        for w in Desktop(backend="uia").windows():
            try:
                if w.is_visible() and w.window_text():
                    out.append(w.window_text()[:60])
            except Exception:
                pass
        return out[:12]

    def snapshot(self, limit=70):
        """Numbered list of what is clickable in the active window."""
        self.items = []
        if not IS_WIN:
            return "", []
        from pywinauto import Desktop
        try:
            win = Desktop(backend="uia").window(active_only=True)
            self.last_title = win.window_text()
            lines = []
            for c in win.descendants():
                try:
                    ct = c.element_info.control_type
                    if ct not in CONTROL_TYPES:
                        continue
                    name = (c.window_text() or "").strip()
                    if ct != "Edit" and not name:
                        continue
                    r = c.rectangle()
                    if r.width() <= 2 or r.height() <= 2:
                        continue
                    self.items.append(c)
                    val = ""
                    if ct == "Edit":
                        try:
                            val = " = " + (c.get_value() or "")[:40]
                        except Exception:
                            pass
                    lines.append(f"[{len(self.items) - 1}] {ct}: {name[:60]}{val}")
                    if len(self.items) >= limit:
                        break
                except Exception:
                    continue
            return self.last_title, lines
        except Exception:
            return "", []

    def screenshot_b64(self, width=1024):
        import pyautogui
        img = pyautogui.screenshot()
        img = img.resize((width, int(img.height * width / img.width)))
        buf = io.BytesIO(); img.save(buf, "PNG")
        return base64.b64encode(buf.getvalue()).decode()

    # ----- hands -----
    def click_index(self, i):
        c = self.items[int(i)]
        name = (c.window_text() or "")
        try:
            c.invoke()
        except Exception:
            try:
                c.click_input()
            except Exception:
                c.set_focus(); import pyautogui; pyautogui.press("enter")
        return name

    def click_name(self, label, timeout=6):
        """Click the control whose text best matches `label` (Persian labels are translated)."""
        wants = [norm(label)]
        if label.strip() in LABELS:
            wants.append(norm(LABELS[label.strip()]))
        t0 = time.time()
        while time.time() - t0 < timeout:
            self.snapshot(200)
            best = None
            for i, c in enumerate(self.items):
                n = norm(c.window_text() or "")
                if not n:
                    continue
                for w in wants:
                    if n == w or (w and (w in n or n in w) and len(n) > 2):
                        best = i if best is None or n == w else best
            if best is not None:
                return self.click_index(best)
            time.sleep(1)
        return None

    def type_text(self, text, enter=False):
        import pyautogui
        if all(ord(ch) < 128 for ch in text):
            pyautogui.write(text, interval=0.02)
        else:  # Persian etc.: paste through the clipboard
            run_ps("Set-Clipboard -Value @'\n" + text + "\n'@")
            pyautogui.hotkey("ctrl", "v")
        if enter:
            pyautogui.press("enter")

    def key(self, combo):
        import pyautogui
        keys = [k.strip().lower() for k in re.split(r"[+ ]", combo) if k.strip()]
        pyautogui.hotkey(*keys) if len(keys) > 1 else pyautogui.press(keys[0])

    def scroll(self, n):
        import pyautogui
        pyautogui.scroll(int(n) * 120)

    def navigate(self, labels, say=lambda s: None):
        """Offline step-by-step navigation: click each label in order (Control Panel > Programs > Uninstall...)."""
        for lab in labels:
            hit = self.click_name(lab)
            if not hit:
                say(f"«{lab}» را روی صفحه پیدا نکردم."); return False
            say(f"• «{hit}»"); time.sleep(1.2)
        return True
