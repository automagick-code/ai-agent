"""For the security bot (core/guard.py): which step with mouse and keyboard is his decision, and which command can not be undone."""
from __future__ import annotations

import re
from pathlib import Path

from . import kinds, watch
from .guard_limits import MONEY, OUT, SECRET, SECURITY_SAID

FINAL = {"send": "it leaves this PC", "discard": "saved work is thrown away", "install": "a program is installed or removed", "admin": "it changes Windows itself",
         "registry": "it changes the Windows registry", "power": "it can not be undone"}
BROWSER = re.compile(r"(?:chrome|edge|brave|firefox|opera|vivaldi|outlook|thunderbird|mail|whatsapp|telegram|discord|slack|teams|steam|store)\W*$", re.I)
TERMINAL = re.compile(r"powershell|command prompt|terminal|cmd\.exe|\bbash\b|\bubuntu\b|registry editor|^run$|task manager|services", re.I)


def window(access, args: dict) -> str:
    """Mouse and keyboard: why this step is his decision, "" = nothing special. A yes of the bot counts for the ordinary steps of a reply only."""
    from . import hands
    view = hands._view.get(access.chat_id) or {}
    title, op, rows = str(args.get("window") or view.get("title") or ""), str(args.get("op") or "").lower(), view.get("controls") or []
    if op in ("windows", "look", "see", "wait", "scroll", "focus", ""):
        return ""

    def called(on) -> str:
        text = str(on or "").strip()
        return str(rows[int(text) - 1].get("name") or "") if text.isdigit() and 0 < int(text) <= len(rows) else text
    if view.get("title") and title.lower() in str(view["title"]).lower():
        title = str(view["title"])                    # the whole of it, not the part the model wrote
    pressed, keys = f"{called(args.get('on'))} {called(args.get('to'))}".strip(), str(args.get("keys") or "").lower()
    if TERMINAL.search(title) or re.search(r"\bwin\b|\bcmd\b|\bdelete\b|\bdel\b|alt\+f4", keys):
        return "it could start or delete anything that way"
    for pattern, said in ((SECURITY_SAID, "it may touch security settings"), (MONEY, "it may cost money"), (SECRET, "it has to do with passwords or keys"), (OUT, "it may send, delete or install something")):
        if pattern.search(f"{title} {pressed}"):
            return said
    blind = op in ("click", "double", "right", "drag") and (not pressed or pressed.isdigit()) or op == "key" or op == "type" and "\n" in str(args.get("text") or "")
    return "the app can not see what this would press there" if blind and (not title or BROWSER.search(title)) else ""


def final(access, command: str, cwd) -> str:
    """A command his switches say yes to: why it can not be undone, "" = it can."""
    where = access.resolve(cwd or ".")
    acts, touched = kinds.look(command, where)
    for act, why in FINAL.items():
        if act in acts:
            return why
    if "delete" not in acts:
        return ""
    if not access.opt("keep.watch") or access.opt("keep.gone") is False or re.search(r"\bClear-RecycleBin\b|\bsdelete\b", command, re.I):
        return "no copy is kept, so it is deleted for good"
    areas, skip = watch.areas(access, command, where), {s.lower() for s in access.opt.lines("keep.skip")}
    for name, way, _line in touched:
        path = Path(name.split("*")[0].split("?")[0]).expanduser()
        area = next((a for a in areas if path == a or a in path.parents or path in a.parents), None)
        if way == "delete" and (area is None or any(p.lower() in skip for p in path.parts[len(area.parts):])):
            return "no copy is kept there, so it is deleted for good"
    return ""
