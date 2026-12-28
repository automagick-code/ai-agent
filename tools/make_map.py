"""Writes docs/MAP.md: every file of the app with the first sentence it says about itself. Made anew with each version, so it is never out of date. python -m tools.make_map"""
from __future__ import annotations

import ast
import re
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
PARTS = (("core", "*.py", "The work itself: nothing here knows about the page"), ("web", "*.py", "What the page asks: one file for each part, its addresses stand in ROUTES at the end"), ("static/js", "*.js", "The page"),
         ("extension", "*.js", "The extension for his browser"), ("tasks", "*.py", "Tests with the real model"), ("tools", "*.py", "Small helpers for building"))


def says(file: Path) -> str:
    text = file.read_text(encoding="utf-8", errors="replace")
    if file.suffix == ".py":
        try:
            said = ast.get_docstring(ast.parse(text)) or ""
        except SyntaxError:
            said = ""
    else:
        m = re.match(r"\s*(?:/\*+(.*?)\*/|((?://[^\n]*\n)+))", text, re.S)
        said = re.sub(r"(?m)^\s*(?://|\*)\s?", "", (m[1] or m[2]) if m else "")
    first = re.match(r"(.+?[.:!?])(?:\s|$)", " ".join(said.split()))
    return (first[1] if first else " ".join(said.split()))[:170]


def make() -> str:
    out = ["# Map: which file does what", "Made by `tools/make_map.py` from the first sentence of each file. Do not edit: change the file instead. How the parts work together stands in the other files of this folder; how to change something: `CHANGING.md`.", ""]
    for folder, shape, about in PARTS:
        out += [f"## {folder}", f"{about}.", ""]
        out += [f"- `{f.relative_to(HOME).as_posix()}` {says(f)}".rstrip() for f in sorted((HOME / folder).rglob(shape)) if "__pycache__" not in f.parts and f.name != "__init__.py"] + [""]
    return "\n".join(out)


if __name__ == "__main__":
    (HOME / "docs" / "MAP.md").write_text(make(), encoding="utf-8", newline="\n")
    print("docs/MAP.md")
