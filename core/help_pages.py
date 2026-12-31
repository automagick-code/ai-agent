"""THE HELP (his word 12-30 20:51 and 21:10: "real help files"; one manual with a search, and a ? on each page that opens it at the right place). The texts are help/*.md; a comment on top of each says its name, which page of the settings opens it, and which files of the program it describes (tools/help_check.py: is it still true?).
The list of all settings is not written by anybody: it is made here from the settings themselves."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from . import options

ORDER = ("first-steps", "chat", "permissions")        # the others follow by name
_TOP = re.compile(r"\A<!--\n(.*?)\n-->\n", re.S)


def read(file: Path) -> dict:
    text = file.read_text(encoding="utf-8")
    top = _TOP.match(text)
    if not top:
        raise ValueError(f"{file.name} has no comment on top")
    told = dict((k.strip(), v.strip()) for k, _, v in (line.partition(":") for line in top[1].splitlines()))
    return {"id": file.stem, "title": told["page"], "opens": told.get("opens", ""), "files": [f.strip() for f in told.get("files", "").split(",") if f.strip()], "text": text[top.end():]}


def pages(root) -> list[dict]:
    place = {name: n for n, name in enumerate(ORDER)}
    return sorted((read(f) for f in (Path(root) / "help").glob("*.md")), key=lambda p: (place.get(p["id"], 99), p["title"]))


def mark(root, page: dict) -> str:
    """A fingerprint of all the files a page describes."""
    out = hashlib.sha256()
    for name in page["files"]:
        out.update(name.encode() + b"\0" + (Path(root) / name).read_bytes().replace(b"\r\n", b"\n"))
    return out.hexdigest()[:16]


def _word(item: dict, value) -> str:
    if value is True or value is False:
        return "On" if value else "Off"
    names = dict((c[0], c[1]) for c in item.get("choices") or [])
    text = str(names.get(value, value)).strip()
    return (text.replace("\n", ", ")[:80] or "empty") + (f" {item['unit']}" if item.get("unit") and text else "")


def settings(now: dict) -> list[dict]:
    """Every setting: what it does, what is usual, what it is set to here. Keys are never shown."""
    page, out = options.page(now), []
    answers = {a: name for a, name in page["answers"]}

    def add(group: str, item: dict, names: dict | None = None) -> None:
        say = (lambda v: names.get(v, v)) if names else lambda v: _word(item, v)
        hidden = bool(item.get("secret"))
        out.append({"group": group, "label": item["label"], "help": item.get("help", ""), "usual": "empty" if hidden else say(item["default"]), "now": ("set" if item["value"] else "empty") if hidden else say(item["value"]), "changed": item["value"] != item["default"]})
    for item in page["acts"]:
        add("Permissions, one by one", item, answers)
    for p in page["places"]:
        for cell, way in zip(p["cells"], ("read", "change", "delete")):
            add("Permissions, files by where they are", {**cell, "label": f"{p['label']}: {way}", "help": p["help"]}, answers)
    for group in page["groups"]:
        for item in group["items"]:
            add(group["title"], item)
    return out
