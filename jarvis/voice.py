"""Offline speech: Vosk (Persian) for listening, Piper (Persian voice) for speaking."""
import json, os, queue, subprocess, sys, tempfile, threading, wave, array
from pathlib import Path
from .memory import data_dir
from .winutil import CREATE_NO_WINDOW


def app_dir():
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent


def find(rel_patterns):
    for root in (data_dir() / "models", app_dir() / "models", app_dir()):
        for pat in rel_patterns:
            for p in root.glob(pat):
                return p
    return None


def command_vocabulary():
    """All words Jarvis knows as commands/apps -> Vosk grammar (much more accurate than free dictation)."""
    from .brain import _res, APP_ALIASES, FOLDER_ALIASES
    from .textfa import norm
    words = set()
    data = json.loads(_res("intents.json").read_text(encoding="utf-8"))
    for texts in data.values():
        for t in texts:
            words.update(norm(t).split())
    for k in list(APP_ALIASES) + list(FOLDER_ALIASES):
        words.update(norm(k).split())
    words.update("صفر یک دو سه چهار پنج شش هفت هشت نه ده درایو دی سی ای اف جی بازی نصب کن را رو و بعد فایرفاکس کروم".split())
    return sorted(w for w in words if w and not w.isascii() or len(w) > 2) + ["[unk]"]


class Ears:
    def __init__(self, on_text, on_level, on_partial=lambda t: None, on_error=lambda m: None):
        self.on_text, self.on_level, self.on_partial, self.on_error = on_text, on_level, on_partial, on_error
        self.running = False
        self.mode = "command"      # 'command' = biased to Jarvis vocabulary, 'free' = open dictation
        self.model_dir = find(["vosk-model*", "vosk/*"])

    @property
    def available(self):
        return self.model_dir is not None

    def start(self):
        if self.running or not self.available:
            return False
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()
        return True

    def stop(self):
        self.running = False

    def _loop(self):
        try:
            self._run()
        except Exception as e:  # noqa
            self.running = False
            self.on_error(f"شنیدن شروع نشد: {e}")

    def _run(self):
        import sounddevice as sd
        from vosk import Model, KaldiRecognizer, SetLogLevel
        SetLogLevel(-1)
        model = Model(str(self.model_dir))
        rec = None
        if self.mode == "command":
            try:
                rec = KaldiRecognizer(model, 16000, json.dumps(command_vocabulary(), ensure_ascii=False))
            except Exception:
                rec = None
        rec = rec or KaldiRecognizer(model, 16000)
        q = queue.Queue()

        def cb(indata, frames, t, status):
            q.put(bytes(indata))
        with sd.RawInputStream(samplerate=16000, blocksize=4000, dtype="int16", channels=1, callback=cb):
            while self.running:
                try:
                    data = q.get(timeout=0.5)
                except queue.Empty:
                    continue
                a = array.array("h", data)
                lvl = (sum(abs(x) for x in a) / max(1, len(a))) / 6000.0
                self.on_level(min(1.0, lvl))
                if rec.AcceptWaveform(data):
                    txt = json.loads(rec.Result()).get("text", "").strip()
                    if txt:
                        self.on_text(txt)
                else:
                    p = json.loads(rec.PartialResult()).get("partial", "")
                    if p:
                        self.on_partial(p)


class Mouth:
    def __init__(self, on_level, on_error=lambda m: None):
        self.on_level, self.on_error = on_level, on_error
        self.last_error = None
        self.exe = find(["piper/piper.exe", "piper.exe"])
        self.voice = find(["*fa_IR*.onnx", "piper/*fa_IR*.onnx"])
        self._patch_config()
        self.enabled = True
        self.lock = threading.Lock()

    def _patch_config(self):
        """Piper crashes on voice configs with multi-codepoint phoneme keys; remove them once."""
        try:
            cfg = Path(str(self.voice) + ".json")
            if self.voice and cfg.exists():
                data = json.loads(cfg.read_text(encoding="utf-8"))
                m = data.get("phoneme_id_map", {})
                bad = [k for k in m if len(k) > 1]
                if bad:
                    for k in bad:
                        del m[k]
                    cfg.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    @property
    def available(self):
        return bool(self.exe and self.voice)

    def speak(self, text, done=lambda: None):
        threading.Thread(target=self._speak, args=(text, done), daemon=True).start()

    def _speak(self, text, done):
        if not (self.enabled and self.available):
            done(); return
        text = text.replace("```", " ").replace("•", " ")[:600]
        with self.lock:
            try:
                out = os.path.join(tempfile.gettempdir(), "jarvis_tts.wav")
                if os.path.exists(out):
                    os.remove(out)
                r = subprocess.run([str(self.exe), "-m", str(self.voice), "-f", out], input=text.encode("utf-8"),
                                   creationflags=CREATE_NO_WINDOW, timeout=120, capture_output=True, cwd=str(Path(self.exe).parent))
                if r.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) < 2000:
                    err = (r.stderr or b"").decode("utf-8", "replace")[-300:]
                    self._fail(f"تولید صدا ناموفق بود (کد {r.returncode}). {err}")
                else:
                    self._play(out)
            except Exception as e:  # noqa
                self._fail(f"پخش صدا خطا داد: {e}")
        done()

    def _fail(self, msg):
        if msg != self.last_error:
            self.last_error = msg
            self.on_error(msg)

    def _play(self, path):
        import time
        try:
            try:
                import winsound
            except ImportError:
                winsound = None
            with wave.open(path) as w:
                rate, n = w.getframerate(), w.getnframes()
                raw = w.readframes(n)
            samples = array.array("h", raw)
            chunk = int(rate * 0.05)
            if sys.platform.startswith("win"):
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            else:
                subprocess.Popen(["aplay", "-q", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for i in range(0, len(samples), chunk):
                seg = samples[i:i + chunk]
                if seg:
                    self.on_level(min(1.0, (sum(abs(x) for x in seg) / len(seg)) / 9000.0))
                time.sleep(0.05)
            self.on_level(0)
        except Exception as e:  # noqa
            self._fail(f"پخش صدا خطا داد: {e}")
