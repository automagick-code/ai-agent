"""The App job (12-20): the user asks the app itself to remember something, forget a memory, or change one of its settings.

The model only judges WHICH setting or memory is meant (the note lists them); the app shows the change, waits for the user's
yes, makes it and reads it back. Permissions (what it may run, which files it may touch) are never changed here: the model
cannot change those (options.py), so the app says where the user changes them."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .. import options

_SET = re.compile(r"^\s*set\s+([\w.]+)\s*(?:=|to)\s*(.+?)\s*$", re.I | re.M)
_REMEMBER = re.compile(r"^\s*remember\s*:\s*(.+?)\s*$", re.I | re.M)
_FORGET = re.compile(r"^\s*forget\s*:?\s*#?(\d+)\b", re.I | re.M)
_YES = re.compile(r"^\W*(?:yes|yep|yeah|y|ok(?:ay)?|sure|go(?: ahead)?|do it|please do|fine|correct|right|sounds good|approved?)\b", re.I)
_NO = re.compile(r"\b(?:no|nope|don'?t|do not|cancel|stop|never ?mind|wait)\b", re.I)


def _secret(s: dict) -> bool:
    """Keys and passwords: never listed (their value would go into the prompt), never set by this job."""
    return s["type"] == "text" and bool(re.search(r"\bkey\b|token|password|secret", f"{s['id']} {s['label']}", re.I))


AUTONOMY = {"plan.pick"}   # 12-21 bench app_permission: "let yourself install without asking" set plan.pick = install. Permissions:
                           # what the app may do without asking the user. Only the user changes them, on the Tools page.


def listing(settings: dict) -> str:
    """Every setting the app job may change: key, name, value now, what values it takes. Short, for the note."""
    opt = options.Options(settings)
    rows = []
    for _gid, title, items in options.GROUPS:
        for s in items:
            if _secret(s) or s["id"] in AUTONOMY:
                continue
            kind = s["type"]
            takes = ("on/off" if kind == "switch" else f"{s['min']}-{s['max']} {s.get('unit', '')}".strip() if kind == "number"
                     else "/".join(c[0] for c in s["choices"]) if kind == "choice" else "text")
            rows.append(f"{s['id']}: {title} / {s['label']} = {_shown(opt(s['id']))} ({takes})")
    return "\n".join(rows)


def _shown(value) -> str:
    if value is True:
        return "on"
    if value is False:
        return "off"
    text = " ".join(str(value).split())
    return text[:60] + ("..." if len(text) > 60 else "")


def wanted(answer: str) -> dict:
    """What the decide step said should change: {"set": [(key, value)], "remember": [words], "forget": [ids]}."""
    text = str(answer or "")
    return {"set": [(k, re.split(r"\s+\(|\s+[-\u2014#]\s|\s*;", v, maxsplit=1)[0].strip("`\"'*. ")) for k, v in _SET.findall(text)], "remember": [w.strip("`\"' ") for w in _REMEMBER.findall(text)],
            "forget": [int(n) for n in _FORGET.findall(text)]}


def value_for(key: str, raw: str):
    """The user's words as the setting's value (on/off -> True/False, numbers as numbers). ValueError if it does not fit."""
    rule = options.SETTINGS.get(key)
    if rule and _secret(rule):
        raise ValueError(f"{rule['label']} is a key: only you type it in, on the Tools page.")
    if key in AUTONOMY:
        raise ValueError(f"{key} is a permission (what I may do without asking you). Only you change those, on the Tools page.")
    if not rule or rule in options.HIDDEN:
        if key.startswith(("do.", "file.", "tool.")):
            raise ValueError(f"{key} is a permission. Only you change those, on the Tools page.")
        raise ValueError(f"There is no setting called {key}.")
    low = str(raw).strip().lower()
    if rule["type"] == "switch":
        if low in ("on", "true", "yes", "1", "enabled", "enable"):
            return True
        if low in ("off", "false", "no", "0", "disabled", "disable"):
            return False
        raise ValueError(f"{rule['label']}: on or off.")
    return options.clean(key, raw)


def plan_of(want: dict, settings: dict) -> tuple[list[str], list[str]]:
    """(lines saying what will change, problems). For the ask step and for the check."""
    opt = options.Options(settings)
    lines, bad = [], []
    for key, raw in want["set"]:
        try:
            new = value_for(key, raw)
            lines.append(f"setting {key} ({options.SETTINGS[key]['label']}): {_shown(opt(key))} -> {_shown(new)}")
        except ValueError as exc:
            bad.append(str(exc))
    lines += [f"remember: {w}" for w in want["remember"]]
    lines += [f"forget memory #{n}" for n in want["forget"]]
    return lines, bad


def said_yes(reply: str) -> bool:
    text = " ".join(str(reply or "").split())
    return bool(_YES.search(text)) and not _NO.search(text[:40].lower().replace("no problem", ""))


def write_settings(base: Path, changes: dict) -> dict:
    """Writes the "agent" part of settings.json (the app reads the file again on its next look). Returns the new part."""
    path = Path(base) / "config" / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    data["agent"] = options.change(data, changes)
    tmp = path.with_suffix(".appjob")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return data["agent"]


def read_settings(base: Path) -> dict:
    path = Path(base) / "config" / "settings.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
