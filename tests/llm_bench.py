"""Benchmarks the local planner model (set JARVIS_MODEL). Prints one report line."""
import os, sys, tempfile, time, traceback
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())
os.environ.setdefault("JARVIS_HOME", str(ROOT))
from jarvis.assistant import Assistant  # noqa: E402
ai = Assistant(lambda t: None)
REPORT = []


def check(name):
    def deco(fn):
        try:
            REPORT.append(f"PASS  {name}  ({fn()})")
        except Exception as e:  # noqa
            REPORT.append(f"FAIL  {name}: {type(e).__name__}: {e}"); traceback.print_exc()
        return fn
    return deco


@check("LLM planner (local model) on 6 requests")
def _():
    from jarvis.llm import Chat
    ai.chat = Chat()
    if not ai.chat.available:
        return "skipped (no model)"
    plan_cases = [("فایرفاکس رو باز کن و دانلود هلو ۲ رو سرچ کن", {"open_app", "web_search"}), ("حافظه رو آزاد کن", {"optimize_pc"}),
                  ("یه فایل نوت پد باز کن و سلام بنویس توش", {"open_app", "type_text"}), ("صدای سیستم رو کم کن", {"press_key", "agent", "chat"}),
                  ("پوشه دانلودهام رو مرتب کن", {"organize_folder"}), ("دیسکم چقدر جا داره", {"sys_info", "run_command"})]
    good, t0 = 0, time.time()
    lines = []
    for text, expect in plan_cases:
        ex = "\n".join(f'- "{p}" => {i}' for p, i, _s, _a in ai.model.neighbors(text, 6))
        from jarvis.smart import PLAN_SYSTEM, SCHEMA, normalize_plan
        plan = ai.chat.json(PLAN_SYSTEM, f"Similar known requests:\n{ex}\nRequest: {text}", schema=SCHEMA)
        skills = {st["skill"] for st in normalize_plan(plan)}
        ok = bool(skills) and skills <= (expect | {"chat", "ask"}) and bool(skills & expect)
        good += ok
        lines.append(f"{'ok' if ok else 'no'}:{sorted(skills)}")
    return f"{ai.chat.model_name}: {good}/6 in {time.time() - t0:.0f}s :: " + " ".join(lines)



print("\n".join(REPORT))
ai.chat.stop()
