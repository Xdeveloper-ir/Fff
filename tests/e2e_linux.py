"""End-to-end checks that run in CI on Linux (Xvfb): real windows, real OCR clicks, real TTS->STT, real web search,
and (optionally) the local LLM planner. Prints a report; exits 0 always so the report can be published."""
import json, os, shutil, subprocess, sys, tempfile, time, traceback, wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())
os.environ.setdefault("JARVIS_HOME", str(ROOT))
REPORT = []


def alive(name):
    import psutil
    return any(name in (p.info["name"] or "") and p.status() != "zombie" for p in psutil.process_iter(["name"]))


def check(name):
    def deco(fn):
        t = time.time()
        try:
            res = fn()
            REPORT.append(f"PASS  {name}" + (f"  ({res})" if res else "") + f"  [{time.time() - t:.1f}s]")
        except Exception as e:  # noqa
            REPORT.append(f"FAIL  {name}: {type(e).__name__}: {e}")
            traceback.print_exc()
        return fn
    return deco


from jarvis import brain, gamefind, ocr, webagent, winknow, winutil  # noqa: E402
from jarvis.assistant import Assistant  # noqa: E402

SAID = []
ai = Assistant(lambda t: SAID.append(t))
ai.ask = lambda q, timeout=300, raw=False: ("" if raw else True)


@check("routing: 14 Persian/English commands")
def _():
    cases = {"استارت منو رو باز کن": "system_ui", "دانلود جی تی ای ۳ رو باز کن": "web_search", "یک سایت به ظاهر خوب رو باز کن": "pick_site",
             "ماشین حساب رو باز کن": "open_app", "همونو ببند": "close_app", "در نوت پد بنویس سلام": "type_text",
             "روی Install کلیک کن": "click_ui", "سیستم رو سبک کن": "optimize_pc", "فولدر دانلود رو مرتب کن": "organize_folder",
             "ذخیره کن": "press_key", "ادامه بده": "continue_", "dns رو تغییر بده": "agent", "این بازی رو نصب کن": "install_game",
             "ساعت چنده": "time_date"}
    bad = {q: brain.route(q, ai.model)[0] for q, e in cases.items() if brain.route(q, ai.model)[0] != e}
    assert not bad, bad
    return "14/14"


@check("multi-clause: Firefox + download + good site")
def _():
    cl = ai.split_clauses("فایرفکس رو باز کن و دانلود جی تی ای ۳ رو باز کن و یک سایت به ظاهر خوب رو باز کن")
    assert len(cl) == 3, cl
    assert webagent.detect_browser(cl[0]) == "firefox"
    assert webagent.clean_query("دانلود جی تی ای ۳ از سایت به ظاهر خوب") == "download gta 3"
    return " | ".join(cl)


@check("windows knowledge: start menu / desktop / recycle bin")
def _():
    assert winknow.match_system_ui("استارت منو رو باز کن") == ("keys", "win")
    assert winknow.match_system_ui("سطل زباله رو باز کن")[0] == "open"


@check("open app + verify + close (xcalc)")
def _():
    SAID.clear(); ai.handle("ماشین حساب رو باز کن"); time.sleep(1)
    assert alive("xcalc"), SAID
    ai.handle("ماشین حساب رو ببند"); time.sleep(1)
    assert not alive("xcalc"), SAID
    return SAID[-1]


@check("context: 'همونو ببند' closes the last opened app")
def _():
    ai.handle("xterm رو باز کن"); time.sleep(1.5)
    assert alive("xterm"), "xterm did not start"
    ai.handle("همونو ببند"); time.sleep(1)
    assert not alive("xterm"), "still running"


@check("organize folder + undo")
def _():
    d = Path(tempfile.mkdtemp()); [(d / n).write_text("x") for n in ("a.jpg", "b.pdf", "c.mp3", "d.zip", "e.weird")]
    SAID.clear(); ai.handle(f"فولدر {d} رو مرتب کن")
    subs = sorted(p.name for p in d.iterdir() if p.is_dir())
    assert len(subs) >= 4, subs
    ai.handle("برگردون مرتب"); assert (d / "a.jpg").exists()
    return f"{len(subs)} folders"


@check("learn folder + game search + setup detection")
def _():
    base = Path(tempfile.mkdtemp()); g = base / "Game File" / "Halo 2"; g.mkdir(parents=True)
    (g / "setup.exe").write_text("x"); (g / "unins000.exe").write_text("x"); (base / "Games").mkdir()
    r = gamefind.parse_install(f"یه بازی داخل پوشه game file و اسم بازی هلو ۲ هست داخل پوشه games نصب کن")
    assert r["name"] == "هلو 2" and r["dest"] == "games", r
    found = gamefind.find_game("هلو 2", gamefind.find_dir("game file", [str(base)]))
    assert found and found[0].endswith("Halo 2"), found
    assert gamefind.find_setup_in(found[0]).endswith("setup.exe")


@check("silent-install detection (Inno/NSIS/MSI)")
def _():
    from jarvis.installer_bot import sniff, silent_cmd
    f = tempfile.mktemp(suffix=".exe"); open(f, "wb").write(b"MZ" + b"\0" * 500 + b"Inno Setup Setup Data (6.2.0)")
    assert sniff(f) == "inno" and "/VERYSILENT" in silent_cmd("inno", f, "/tmp/x")


TK = '''
import tkinter as tk, sys
r = tk.Tk(); r.geometry("560x340+60+60"); r.title("Setup - Demo Game")
tk.Label(r, text="Welcome to the Demo Game Setup Wizard", font=("DejaVu Sans", 18)).pack(pady=18)
def go(): open(sys.argv[1], "w").write("clicked"); r.destroy()
tk.Button(r, text="Install", font=("DejaVu Sans", 22), width=9, height=2, command=go).pack(pady=18)
r.mainloop()
'''


@check("OCR sees a custom window and clicks 'Install' by voice-like command")
def _():
    flag = tempfile.mktemp(); script = tempfile.mktemp(suffix=".py"); open(script, "w").write(TK)
    p = subprocess.Popen([sys.executable, script, flag]); time.sleep(2.5)
    SAID.clear(); ai.handle("روی Install کلیک کن"); time.sleep(1.5)
    p.terminate()
    assert os.path.exists(flag), SAID
    return SAID[-1]


@check("OCR installer bot path (finds forward button on screen)")
def _():
    flag = tempfile.mktemp(); script = tempfile.mktemp(suffix=".py"); open(script, "w").write(TK)
    p = subprocess.Popen([sys.executable, script, flag]); time.sleep(2.5)
    hit = ocr.click_text(["install", "next"]); time.sleep(1); p.terminate()
    assert hit and os.path.exists(flag)


@check("ranking prefers relevant result over generic download page")
def _():
    res = [("Download Windows 10 Disc Image", "https://www.microsoft.com/en-us/software-download/windows10"),
           ("GTA III - Download pc game", "https://example-games.com/gta-3-download")]
    assert "gta" in webagent.rank(res, "download gta 3 pc")[1]


@check("web search (bing/ddg/google) + ranking + browser choice")
def _():
    res = webagent.search("download gta 3 pc")
    assert res, "no results from any engine"
    best = webagent.rank(res, "download gta 3 pc")
    return f"engine={webagent.search.last_engine}, {len(res)} results, best={best[1][:60]} | top: " + " ; ".join(t[:40] for t, _ in res[:4])


def _models():
    for root in (ROOT / "models", Path(os.environ["APPDATA"]) / "Jarvis" / "models"):
        if root.exists():
            return root
    return None


@check("TTS (Piper, Persian) -> STT (Vosk, Persian) round trip")
def _():
    from jarvis.voice import find
    exe, voice, vosk = find(["piper/piper", "piper/piper.exe"]), find(["*fa_IR*.onnx", "piper/*fa_IR*.onnx"]), find(["vosk-model*"])
    assert exe and voice and vosk, (exe, voice, vosk)
    out = tempfile.mktemp(suffix=".wav")
    r = subprocess.run([str(exe), "-m", str(voice), "-f", out], input="سلام من جارویس هستم، تسک منیجر را باز کن".encode(), capture_output=True, timeout=120, cwd=str(Path(exe).parent))
    assert r.returncode == 0 and os.path.getsize(out) > 5000, r.stderr.decode()[-300:]
    from vosk import Model, KaldiRecognizer
    w = wave.open(out); rec = KaldiRecognizer(Model(str(vosk)), w.getframerate())
    while True:
        d = w.readframes(4000)
        if not d:
            break
        rec.AcceptWaveform(d)
    txt = json.loads(rec.FinalResult())["text"]
    assert txt, "recognizer returned nothing"
    return f"heard: {txt}"


@check("STT command-mode vs free-mode on 3 spoken commands")
def _():
    from jarvis.voice import find, command_vocabulary
    from vosk import Model, KaldiRecognizer, SetLogLevel
    SetLogLevel(-1)
    exe, voice, vosk = find(["piper/piper"]), find(["*fa_IR*.onnx", "piper/*fa_IR*.onnx"]), find(["vosk-model*"])
    model = Model(str(vosk)); gram = json.dumps(command_vocabulary(), ensure_ascii=False)
    out = []
    for phrase, key in (("تسک منیجر رو باز کن", "تسک"), ("کروم رو ببند", "کروم"), ("سیستم رو سبک کن", "سبک")):
        wav = tempfile.mktemp(suffix=".wav")
        subprocess.run([str(exe), "-m", str(voice), "-f", wav], input=phrase.encode(), capture_output=True, timeout=120, cwd=str(Path(exe).parent))
        res = []
        for g in (gram, None):
            w = wave.open(wav); rec = KaldiRecognizer(model, w.getframerate(), g) if g else KaldiRecognizer(model, w.getframerate())
            while True:
                d = w.readframes(4000)
                if not d:
                    break
                rec.AcceptWaveform(d)
            res.append(json.loads(rec.FinalResult())["text"])
        out.append(f"[{phrase}] cmd='{res[0]}' free='{res[1]}'")
    return " ".join(out)


@check("UI renders (offscreen screenshot)")
def _():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from jarvis import ui
    app = QApplication.instance() or QApplication([]); ui.load_font(app)
    w = ui.MainWindow(); w.show(); app.processEvents()
    ok = w.grab().save(str(ROOT / "ui_shot.png")); w.close()
    assert ok


print("\n".join(REPORT))
(ROOT / "test_report.txt").write_text("\n".join(REPORT), encoding="utf-8")
ai.chat.stop() if hasattr(ai.chat, "stop") else None
