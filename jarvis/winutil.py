"""OS helpers. Windows is the main target; every function also works on Linux (used for the Linux build and for CI tests)."""
import ctypes, difflib, os, re, shutil, subprocess, sys, time
from pathlib import Path

IS_WIN = sys.platform.startswith("win")
CREATE_NO_WINDOW = 0x08000000 if IS_WIN else 0

PROTECTED = {n.lower() for n in """system idle process system registry smss.exe csrss.exe wininit.exe services.exe lsass.exe
winlogon.exe svchost.exe dwm.exe explorer.exe fontdrvhost.exe sihost.exe taskhostw.exe ctfmon.exe spoolsv.exe
searchindexer.exe runtimebroker.exe shellexperiencehost.exe startmenuexperiencehost.exe securityhealthservice.exe
msmpeng.exe nissrv.exe audiodg.exe conhost.exe wudfhost.exe dllhost.exe jarvis.exe python.exe pythonw.exe
llama-server.exe piper.exe taskmgr.exe systemd xorg xwayland gnome-shell kwin_x11 plasmashell xfce4-session bash zsh sshd
dbus-daemon pulseaudio pipewire gdm3 lightdm sddm xvfb jarvis pytest python3""".split()}

LINUX_ALIAS = {"calc": ["gnome-calculator", "kcalc", "galculator", "xcalc", "mate-calc"],
               "notepad": ["gedit", "mousepad", "xed", "kate", "leafpad", "pluma", "nano"],
               "mspaint": ["pinta", "kolourpaint", "gimp"], "taskmgr": ["gnome-system-monitor", "xfce4-taskmanager", "htop"],
               "explorer": ["nautilus", "thunar", "pcmanfm", "dolphin", "nemo"],
               "cmd": ["gnome-terminal", "xfce4-terminal", "konsole", "xterm"], "powershell": ["gnome-terminal", "xterm"],
               "control": ["gnome-control-center", "systemsettings5", "xfce4-settings-manager"],
               "chrome": ["google-chrome", "chromium", "chromium-browser"], "msedge": ["microsoft-edge"],
               "winword": ["libreoffice --writer"], "excel": ["libreoffice --calc"], "vlc": ["vlc"]}


def home():
    return Path(os.path.expanduser("~"))


def known_folder(name):
    p = home() / name
    return p if p.exists() else None


def run_cmd(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW, errors="replace")
        return (r.stdout + r.stderr).strip()
    except Exception as e:  # noqa
        return f"خطا: {e}"


def run_ps(cmd, timeout=60):
    """PowerShell on Windows, the shell on Linux. Returns combined output."""
    if not IS_WIN:
        return run_cmd(cmd, timeout)
    exe = shutil.which("powershell") or "powershell"
    try:
        r = subprocess.run([exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                           capture_output=True, text=True, timeout=timeout, creationflags=CREATE_NO_WINDOW,
                           encoding="utf-8", errors="replace")
        return (r.stdout + r.stderr).strip()
    except Exception as e:  # noqa
        return f"خطا: {e}"


def linux_entries():
    out = {}
    for d in ("/usr/share/applications", str(home() / ".local/share/applications")):
        if os.path.isdir(d):
            for f in os.listdir(d):
                if f.endswith(".desktop"):
                    try:
                        txt = open(os.path.join(d, f), encoding="utf-8", errors="ignore").read()
                        m = re.search(r"^Name=(.+)$", txt, re.M)
                        out[(m.group(1) if m else f[:-8]).lower()] = "desktop:" + f[:-8]
                        out[f[:-8].lower()] = "desktop:" + f[:-8]
                    except OSError:
                        pass
    return out


def start_menu_entries():
    if not IS_WIN:
        return linux_entries()
    dirs = [Path(os.environ.get("ProgramData", "C:/ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
            Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
            home() / "Desktop", Path("C:/Users/Public/Desktop")]
    out = {}
    for d in dirs:
        if d.exists():
            for p in d.rglob("*.lnk"):
                out[p.stem.lower()] = str(p)
    return out


def find_app(name, learned=None):
    """Return something launch() can start, or None."""
    n = name.lower().strip()
    if learned and n in learned:
        return learned[n]
    if not IS_WIN:
        for cand in LINUX_ALIAS.get(n, []) + [n]:
            if shutil.which(cand.split()[0]):
                return cand
    elif n.endswith(":") or n.endswith(".msc") or n in ("control", "explorer", "calc", "notepad", "mspaint", "cmd",
                                                        "powershell", "regedit", "taskmgr", "winword", "excel", "powerpnt"):
        return n
    w = shutil.which(n) or (shutil.which(n + ".exe") if IS_WIN else None)
    if w:
        return w
    if IS_WIN:
        try:
            import winreg
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    k = winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{n}.exe")
                    return winreg.QueryValue(k, None)
                except OSError:
                    pass
        except ImportError:
            pass
    entries = start_menu_entries()
    if n in entries:
        return entries[n]
    close = difflib.get_close_matches(n, list(entries), n=1, cutoff=0.6)
    if close:
        return entries[close[0]]
    for k, v in entries.items():
        if n in k:
            return v
    return None


def launch(target, browser_args=None):
    try:
        if IS_WIN:
            subprocess.Popen(["cmd", "/c", "start", "", target], creationflags=CREATE_NO_WINDOW)
            return True
        quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        if target.startswith("desktop:"):
            subprocess.Popen(["gtk-launch", target[8:]], **quiet)
        elif os.path.isdir(target) or target.startswith(("http://", "https://")) or (os.path.isfile(target) and not os.access(target, os.X_OK)):
            subprocess.Popen(["xdg-open", target], **quiet)
        else:
            subprocess.Popen(target.split(), **quiet)
        return True
    except Exception:
        return False


def ram_info():
    import psutil
    v = psutil.virtual_memory()
    return v.available / 2**20, v.total / 2**20, v.percent


def trim_working_sets():
    """Ask Windows to trim RAM held by all processes (safe, instantly frees memory)."""
    if not IS_WIN:
        return 0
    import psutil
    k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    n = 0
    for p in psutil.process_iter(["pid"]):
        try:
            h = k32.OpenProcess(0x1F0FFF, False, p.info["pid"])
            if h:
                psapi.EmptyWorkingSet(h); k32.CloseHandle(h); n += 1
        except Exception:
            pass
    return n


def heavy_processes(min_mb=70, limit=12):
    import psutil
    me = os.getpid()
    rows = []
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            nm = (p.info["name"] or "").lower()
            if nm in PROTECTED or p.info["pid"] in (0, 1, 4, me):
                continue
            mb = p.info["memory_info"].rss / 2**20
            if mb >= min_mb:
                rows.append((mb, p.info["name"], p.info["pid"]))
        except Exception:
            pass
    rows.sort(reverse=True)
    return rows[:limit]


def empty_recycle_bin():
    if IS_WIN:
        try:
            ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
            return True
        except Exception:
            return False
    return shutil.which("gio") is not None and subprocess.run(["gio", "trash", "--empty"], capture_output=True).returncode == 0


def clean_temp():
    freed = 0
    tmp = Path(os.environ.get("TEMP", "/tmp"))
    cutoff = time.time() - 86400
    for p in list(tmp.rglob("*")):
        try:
            if p.is_file() and p.stat().st_mtime < cutoff:
                s = p.stat().st_size; p.unlink(); freed += s
        except Exception:
            pass
    return freed / 2**20
