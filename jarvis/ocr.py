"""Eyes for custom-drawn windows (game launchers, skinned installers): screenshot -> OCR -> word boxes.
RapidOCR runs on CPU with ONNX; imported lazily so the app still starts if it is missing."""
import re
from .textfa import norm

_engine = None


def engine():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    return _engine


def screenshot():
    """Screen grab that works on Windows and on X11 (Linux) without extra screenshot tools."""
    try:
        from PIL import ImageGrab
        return ImageGrab.grab(xdisplay=None) if not __import__("sys").platform.startswith("win") else ImageGrab.grab()
    except Exception:
        import pyautogui
        return pyautogui.screenshot()


def read_screen(img=None, scale=1.0):
    """List of dicts {text, x, y, w, h, cx, cy} in screen pixels."""
    import numpy as np
    img = img or screenshot()
    arr = np.array(img.convert("RGB"))
    res, _ = engine()(arr)
    out = []
    for box, text, conf in (res or []):
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        x, y, w, h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
        out.append({"text": text.strip(), "x": x, "y": y, "w": w, "h": h, "cx": x + w / 2, "cy": y + h / 2, "conf": float(conf)})
    return out


def find_text(words, items=None):
    """Best OCR item that matches one of `words` (earlier word = higher priority)."""
    items = items if items is not None else read_screen()
    for wd in words:
        w = norm(wd)
        exact = [i for i in items if norm(i["text"]) == w]
        part = [i for i in items if w and w in norm(i["text"]) and len(norm(i["text"])) <= len(w) + 14]
        for group in (exact, part):
            if group:
                return max(group, key=lambda i: i["conf"])
    return None


def click_text(words, items=None):
    import pyautogui
    it = find_text(words, items)
    if not it:
        return None
    pyautogui.click(it["cx"], it["cy"])
    return it["text"]
