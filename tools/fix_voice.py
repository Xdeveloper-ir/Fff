"""Piper (2023.11.14-2) crashes on some Persian voices: 'aɪ is not a single codepoint'.
Fix: drop multi-codepoint keys from phoneme_id_map (the single-codepoint phonemes remain)."""
import json, sys
from pathlib import Path


def fix(cfg_path):
    p = Path(cfg_path)
    try:
        cfg = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return []
    if not isinstance(cfg, dict) or not isinstance(cfg.get("phoneme_id_map"), dict):
        return []
    m = cfg["phoneme_id_map"]
    bad = [k for k in m if len(k) > 1]
    for k in bad:
        del m[k]
    if bad:
        p.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    return bad


if __name__ == "__main__":
    for f in sys.argv[1:]:
        print(f, "removed", fix(f))
