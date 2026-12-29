"""A ready-made question for a stronger model, when the local one is stuck. The last one is kept in logs/help-request.md."""
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
KEPT = ROOT / "logs" / "help-request.md"        # it holds words of the chat, so never in a folder that goes to git
APP = """PROJECT: Symphony, a local AI agent app for Windows, Python with nothing but the standard library.
Its Python is python3152\\python.exe. Files stay under 175 lines. How it is built stands in docs\\README.md."""
TEXT = """You are advising a small local AI agent. You cannot see its files or computer. It can run
PowerShell, read and edit files, and report back. It has little context.
<project>
CURRENT STEP: <step>
DONE WHEN: <done>
WHAT HAPPENED: <happened>
ALREADY TRIED: <tried>
FILES AND CODE: <code>
REPLY RULES: Give ONE short PowerShell command at a time (never a list of several), run from the folder of the
project, that prints a short result. Wait for that result before the next. Edit files with a short Python script,
not by retyping whole files. Say in one line what result means success."""


def build(step, done, happened, tried, code, about_app=True, rules="", most=60, keep=True, project=""):
    """project: the job it is about, in a sentence or two (about() below); "" = this app. rules: other reply rules. keep=False: nothing is written down (core/outside_help.py)."""
    t = TEXT
    if not about_app:       # 12-20: the template describes this app; for any other job those lines are wrong and confuse the helper
        t = t.replace("<project>\n", "")
        t = re.sub(r"REPLY RULES:.*", lambda _m: rules or "REPLY RULES: Answer in short, plain steps. Say in one line what result means success.", t, flags=re.S)
    pairs = (("<project>", project or APP), ("<step>", step), ("<done>", done), ("<happened>", happened), ("<tried>", tried), ("<code>", code))
    for old, new in pairs:
        t = t.replace(old, str(new))
    t = "\n".join(t.splitlines()[:most])
    if not keep:
        return t
    KEPT.parent.mkdir(parents=True, exist_ok=True)
    KEPT.write_text(t + "\n", encoding="utf-8")
    return t


def about(access) -> str:
    """What the job is about, for somebody who knows nothing (his word 12-28 22:16: it spoke of this app while the job was a search for a graphics card). "" = it is this app itself."""
    from . import projects
    number, row = getattr(access, "project_now", None), None
    try:
        row = next((p for p in projects.listing() if p["id"] == number), None) if number else None
    except Exception:                                 # no database: then without the name
        row = None
    root = Path(row["root_path"]) if row and row["root_path"] else None
    if root and (root / "core" / "help_request.py").is_file():
        return ""
    words = [" ".join(str(m).split()) for m in (getattr(access, "his_words", None) or (lambda: []))() if len(str(m).split()) > 3]
    asked = f" The user asked for this: \"{words[-1][:500]}\"" if words else ""
    return (f"PROJECT: {row['name']}, in the folder {root or 'of the chat'}." if row else "PROJECT: none, it is a job from a chat.") + asked
