"""Persian/English text normalisation shared by every module."""
import re

_AR = str.maketrans({"ي": "ی", "ك": "ک", "ۀ": "ه", "ة": "ه", "أ": "ا", "إ": "ا", "ؤ": "و",
                     "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
                     "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4", "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9"})
_DIAC = re.compile(r"[\u064B-\u065F\u0670\u200c\u200d\u200e\u200f]")
_PUNC = re.compile(r"[^\w\s:\\/\.\-]", re.UNICODE)


def norm(s: str) -> str:
    s = (s or "").translate(_AR)
    s = _DIAC.sub(" " if False else "", s)
    s = s.lower()
    s = _PUNC.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def is_persian(s: str) -> bool:
    fa = sum(1 for c in s if "\u0600" <= c <= "\u06ff")
    return fa >= max(1, len(s) // 4)
