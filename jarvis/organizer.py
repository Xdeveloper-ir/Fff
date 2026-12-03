"""Safe folder organiser: moves (never deletes) files into category sub-folders and can undo."""
import json, shutil, time
from pathlib import Path
from .memory import data_dir

CATS = {
    "Images": "jpg jpeg png gif bmp webp svg ico tif tiff heic psd",
    "Videos": "mp4 mkv avi mov wmv flv webm m4v 3gp",
    "Music": "mp3 wav flac aac ogg m4a wma",
    "Documents": "pdf doc docx xls xlsx ppt pptx txt rtf odt csv epub",
    "Archives": "zip rar 7z tar gz iso img",
    "Programs": "exe msi bat cmd apk",
    "Code": "py js ts html css json xml c cpp h cs java sh ps1 lua",
}
EXT = {e: c for c, es in CATS.items() for e in es.split()}
FA = {"Images": "تصاویر", "Videos": "ویدیوها", "Music": "موزیک", "Documents": "اسناد",
      "Archives": "فشرده و ایمیج", "Programs": "برنامه‌ها", "Code": "کد", "Other": "متفرقه"}
LOG = data_dir() / "organize_undo.json"


def organize(folder):
    folder = Path(folder)
    if not folder.is_dir():
        return None, "پوشه پیدا نشد."
    moves, counts = [], {}
    for f in folder.iterdir():
        if not f.is_file() or f.name.startswith(".") or f.suffix.lower() in (".lnk", ".ini"):
            continue
        cat = EXT.get(f.suffix.lower().lstrip("."), "Other")
        dest_dir = folder / FA[cat]
        dest_dir.mkdir(exist_ok=True)
        dest = dest_dir / f.name
        i = 1
        while dest.exists():
            dest = dest_dir / f"{f.stem} ({i}){f.suffix}"; i += 1
        try:
            shutil.move(str(f), str(dest))
            moves.append([str(dest), str(f)])
            counts[FA[cat]] = counts.get(FA[cat], 0) + 1
        except Exception:
            pass
    LOG.write_text(json.dumps({"time": time.time(), "moves": moves}, ensure_ascii=False), encoding="utf-8")
    return counts, None


def undo():
    if not LOG.exists():
        return 0
    data = json.loads(LOG.read_text(encoding="utf-8"))
    n = 0
    for src, dst in reversed(data["moves"]):
        try:
            shutil.move(src, dst); n += 1
        except Exception:
            pass
    LOG.unlink(missing_ok=True)
    return n
