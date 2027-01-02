"""LARGE PICTURES STAY WHOLE (his word 01-01 13:25; his screen is 4K). The model gets a small one, which takes little of its context, and asks for a piece in full size with the tool picture when it can not read something.
The page cuts the pieces when he puts the picture in (static/js/pictures.js), because Python alone can not cut pictures. They lie beside it: pictures/<chat>/full/<name>/ with whole.png, 1.png, 2.png ... and grid.json, which is written last: without it there is nothing whole."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from . import pictures

FULL, MOST = "full", 24                               # the folder; pieces of one picture


def _place(base, chat: str, name: str) -> Path:
    return pictures.path(base, chat, name).parent / FULL / name


def grid(base, chat: str, name: str) -> dict:
    """{w, h, cols, rows}, {} = it was not made smaller."""
    try:
        got = json.loads((_place(base, chat, name) / "grid.json").read_text(encoding="utf-8"))
        return got if all(type(got.get(k)) is int and got[k] > 0 for k in ("w", "h", "cols", "rows")) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def keep(base, chat: str, name: str, part: str, data: bytes) -> None:
    """part: "whole", or the number of a piece."""
    if not re.fullmatch(r"whole|[1-9]\d?", str(part)) or part != "whole" and int(part) > MOST:
        raise ValueError("There is no such piece.")
    kind, _w, _h = pictures.look(data)
    place = _place(base, chat, name)
    place.mkdir(parents=True, exist_ok=True)
    (place / f"{part}.{kind}").write_bytes(data)


def ready(base, chat: str, name: str, w, h, cols, rows) -> None:
    """All pieces are there."""
    made = {"w": w, "h": h, "cols": cols, "rows": rows}
    if any(type(v) is not int or not 0 < v <= pictures.SIDE for v in made.values()) or cols * rows > MOST:
        raise ValueError("That is no picture in pieces.")
    for n in range(1, cols * rows + 1):
        part(base, chat, name, str(n))
    (_place(base, chat, name) / "grid.json").write_text(json.dumps(made), encoding="utf-8")


def part(base, chat: str, name: str, which: str) -> Path:
    place = _place(base, chat, name)
    found = next((f for kind in pictures.KINDS if (f := place / f"{which}.{kind}").is_file() and not f.is_symlink()), None) if re.fullmatch(r"whole|[1-9]\d?", str(which)) else None
    if not found:
        raise ValueError("This piece is not there.")
    return found


def drop(base, chat: str, name: str) -> None:
    shutil.rmtree(_place(base, chat, name), ignore_errors=True)


def told(g: dict, number) -> str:
    """What the model is told about the whole one."""
    return (f"the whole one is {g['w']}x{g['h']}. Something too small to read? The tool picture with number {number} and piece 1 to {g['cols'] * g['rows']} looks at a part in full size: "
            f"{g['cols']} beside each other in {g['rows']} {'row' if g['rows'] == 1 else 'rows'}, 1 is at the top left") if g else ""
