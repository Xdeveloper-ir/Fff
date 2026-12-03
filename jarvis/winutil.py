"""Windows helpers (all imports are lazy/guarded so the code also imports on Linux for tests)."""
import ctypes, os, re, shutil, subprocess, sys, time, difflib
from pathlib import Path

IS_WIN = sys.platform.startswith("win")
CREATE_NO_WINDOW = 0x08000000 if IS_WIN else 0

PROTECTED = {n.lower() for n in """system idle process system registry smss.exe csrss.exe wininit.exe services.exe lsass.exe
winlogon.exe svchost.exe dwm.exe explorer.exe fontdrvhost.exe sihost.exe taskhostw.exe ctfmon.exe spoolsv.exe
searchindexer.exe runtimebroker.exe shellexperiencehost.exe startmenuexperiencehost.exe securityhealthservice.exe
msmpeng.exe nissrv.exe audiodg.exe conhost.exe wudfhost.exe dllhost.exe jarvis.exe python.exe pythonw.exe
llama-server.exe piper.exe taskmgr.exe""".split()}


def home():
    return Path(os.path.expanduser("~"))


def known_folder(name):
    p = home() / name
    return p if p.exists() else None


def run_ps(cmd, timeout=60):
    """Run a PowerShell command and return combined output."""
    exe = shutil.which("powershell") or "powershell"
    try:
        r = subprocess.run([exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                           capture_output=True, text=True, timeout=timeout, creationflags=CREATE_NO_WINDOW,
                           encoding="utf-8", errors="replace")
        return (r.stdout + r.stderr).strip()
    except Exception as e:  # noqa
        return f"خطا: {e}"


def run_cmd(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW, errors="replace")
        return (r.stdout + r.stderr).strip()
    except Exception as e:  # noqa
        return f"خطا: {e}"


def start_menu_entries():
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
    """Return something os.startfile / start can launch, or None."""
    n = name.lower().strip()
    if learned and n in learned:
        return learned[n]
    if n.endswith(":") or n.endswith(".msc") or n in ("control", "explorer", "calc", "notepad", "mspaint", "cmd",
                                                      "powershell", "regedit", "taskmgr", "winword", "excel", "powerpnt"):
        return n
    w = shutil.which(n) or shutil.which(n + ".exe")
    if w:
        return w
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


def launch(target):
    try:
        if IS_WIN:
            if target.endswith(":") or target.endswith(".msc"):
                subprocess.Popen(["cmd", "/c", "start", "", target], creationflags=CREATE_NO_WINDOW)
            else:
                subprocess.Popen(["cmd", "/c", "start", "", target], creationflags=CREATE_NO_WINDOW)
            return True
        subprocess.Popen(["xdg-open", target]); return True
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
    for p in psutil.process_iter(["pid", "name", "memory_info", "username"]):
        try:
            nm = (p.info["name"] or "").lower()
            if nm in PROTECTED or p.info["pid"] in (0, 4, me):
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
    return False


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
