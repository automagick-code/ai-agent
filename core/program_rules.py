"""His list of programs for mouse and keyboard (page Computer use, Browser): allow (no box), ask (a box in each reply), never. A program that is not on it follows the switch "Mouse and keyboard" under Permissions.
It is known by its file (notepad.exe), not by what its window says. Kept in config/program_rules.json; the model can not change it."""
from __future__ import annotations

import json
import re
from pathlib import Path

KNOWN = {"applicationframehost": "Windows apps (Settings, Calculator, Store apps)", "explorer": "Windows Explorer (folders, desktop)", "textinputhost": "Windows' screen keyboard"}      # names that say nothing to him (12-27)
WHAT = ("allow", "ask", "never")


def _file(base) -> Path:
    return Path(base) / "config" / "program_rules.json"


def name(text) -> str:
    return re.split(r"[\\/]", str(text or "").strip().strip('"').lower())[-1].removesuffix(".exe").strip()


def rules(base) -> dict:
    try:
        return {str(k): v for k, v in json.loads(_file(base).read_text(encoding="utf-8")).items() if v in WHAT}
    except (OSError, ValueError, AttributeError):
        return {}


def put(base, program, what: str) -> None:
    """what "" = off the list."""
    program = name(program)
    if not re.fullmatch(r"[\w .+()\-]{1,60}", program):
        raise ValueError("Write the name of the program's file, such as notepad.")
    if what and what not in WHAT:
        raise ValueError("allow, ask or never.")
    now = {k: v for k, v in rules(base).items() if k != program}
    if what:
        now[program] = what
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(dict(sorted(now.items())), indent=1), encoding="utf-8")
    temp.replace(file)


def of(base, program) -> str:
    return rules(base).get(name(program), "") if program else ""


# ---------- letter by letter (his word 12-27 09:09): programs in which pasting and filling do not work. The model types there one letter after the other, and his own key can be kept to these programs ----------
def _letters(base) -> Path:
    return Path(base) / "config" / "program_letters.json"


def letters(base) -> list[str]:
    try:
        return sorted({name(x) for x in json.loads(_letters(base).read_text(encoding="utf-8"))})
    except (OSError, ValueError, TypeError):
        return []


def put_letters(base, program, on: bool) -> None:
    program = name(program)
    if not re.fullmatch(r"[\w .+()\-]{1,60}", program):
        raise ValueError("Write the name of the program's file, such as notepad.")
    now = {x for x in letters(base) if x != program} | ({program} if on else set())
    _letters(base).parent.mkdir(parents=True, exist_ok=True)
    _letters(base).write_text(json.dumps(sorted(now)), encoding="utf-8")
