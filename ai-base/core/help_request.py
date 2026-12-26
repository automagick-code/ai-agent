"""A ready-made question for a stronger model, when the local one is stuck. The last one is kept in logs/help-request.md."""
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
KEPT = ROOT / "ai-base" / "logs" / "help-request.md"        # it holds words of the chat, so never in a folder that goes to git
TEXT = """You are advising a small local AI agent. You cannot see its files or computer. It can run
PowerShell, read and edit files, and report back. It has little context.
PROJECT: local AI agent app for Windows, Python with nothing but the standard library. The app is in ai-base\\,
its Python is python3152\\python.exe. Files stay under 175 lines. How it is built stands in docs\\README.md.
CURRENT STEP: <step>
DONE WHEN: <done>
WHAT HAPPENED: <happened>
ALREADY TRIED: <tried>
RELEVANT CODE: <code>
REPLY RULES: Give ONE short PowerShell command at a time (never a list of several), run from the folder of the
project, that prints a short result. Wait for that result before the next. Edit files with a short Python script,
not by retyping whole files. Say in one line what result means success."""


def build(step, done, happened, tried, code, about_app=True, rules="", most=60, keep=True):
    """rules: other reply rules. keep=False: nothing is written down (core/outside_help.py)."""
    t = TEXT
    if not about_app:       # 12-20: the template describes this app; for any other job those lines are wrong and confuse the helper
        t = re.sub(r"PROJECT:.*?(?=CURRENT STEP:)", "", t, flags=re.S)
        t = re.sub(r"REPLY RULES:.*", lambda _m: rules or "REPLY RULES: Answer in short, plain steps. Say in one line what result means success.", t, flags=re.S)
    pairs = (("<step>", step), ("<done>", done), ("<happened>", happened), ("<tried>", tried), ("<code>", code))
    for old, new in pairs:
        t = t.replace(old, str(new))
    t = "\n".join(t.splitlines()[:most])
    if not keep:
        return t
    KEPT.parent.mkdir(parents=True, exist_ok=True)
    KEPT.write_text(t + "\n", encoding="utf-8")
    return t
