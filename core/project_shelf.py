"""WHAT A PROJECT KEEPS (his word, 12-25 21:57): workflows, research, documents, programs that were made for it stand in its folder, and every chat of the project is told what is there.
Nothing is written down twice: the app looks at the folder itself, so a file he adds or deletes counts at once."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from . import projects

TEXT, OTHER, CODE = {".md", ".txt"}, {".pdf", ".docx", ".xlsx", ".csv", ".pptx", ".html"}, {".py", ".ps1", ".bat", ".js", ".sh"}
SKIP = re.compile(r"^(?:\.|_backup|backup|node_modules|__pycache__|venv|env|build|dist|_helpers$|PLAN\.md$)", re.I)
DEEP, LOOKED, MOST, ONE_KIND = 3, 4000, 40, 25        # folders down; files looked at; rows told; more of one kind in a folder are only counted (hundreds of decompiled files)
KINDS = {"workflows": "workflow", "research": "research"}


def _about(path: Path) -> str:
    if path.suffix.lower() not in TEXT | CODE:
        return ""
    try:
        with path.open(encoding="utf-8", errors="replace") as f:
            lines = [ln.strip() for _, ln in zip(range(12), f)]
    except OSError:
        return ""
    if path.suffix.lower() in CODE:                   # only what a comment says about it, no code
        lines = [ln for ln in lines if re.match(r"(?:#(?!!)|\"\"\"|'''|//|/\*|rem\b|::|<#)", ln, re.I)]
    text = next((ln for ln in lines if re.search(r"[A-Za-z]{3}", ln) and not ln.startswith(("import ", "from ", "#!", "@echo", "---"))), "")
    return text.strip("#\"'*_ `").strip()[:110]


def rows(folder) -> list[dict]:
    """The newest first: {path, name, kind, about, at}; and {name, kind: "many", count} for a heap of files."""
    top, found, seen = Path(folder), {}, 0
    if not folder or not top.is_dir():
        return []
    for at, dirs, files in os.walk(top):
        here = Path(at)
        dirs[:] = [d for d in dirs if not SKIP.match(d)] if len(here.relative_to(top).parts) < DEEP else []
        for name in files:
            seen += 1
            end = Path(name).suffix.lower()
            if seen <= LOOKED and end in TEXT | OTHER | CODE and not SKIP.match(name):
                found.setdefault((here, end), []).append(here / name)
    out = []
    for (here, end), paths in found.items():
        if len(paths) > ONE_KIND:
            out.append({"path": str(here), "name": f"{here.relative_to(top).as_posix()}/*{end}".removeprefix("./"), "kind": "many", "about": f"{len(paths)} files", "at": here.stat().st_mtime})
            continue
        for p in paths:
            part = p.relative_to(top)
            try:
                when = p.stat().st_mtime
            except OSError:
                continue
            out.append({"path": str(p), "name": part.as_posix(), "kind": KINDS.get(part.parts[0], "program" if end in CODE else "document"), "about": _about(p), "at": when})
    first = {"workflow": 0, "research": 1}
    return sorted(sorted(out, key=lambda r: -r["at"]), key=lambda r: first.get(r["kind"], 2))[:MOST]


def note(project_id) -> str:
    """For the start of every chat of this project."""
    p = projects.get(project_id) if project_id is not None else None
    if not p or not p["root_path"]:
        return ""
    got = rows(p["root_path"])
    rule = (f"\nThis chat belongs to the project \"{p['name']}\" ({p['root_path']}). What lasts is saved there, so that the next chat finds it: workflows in workflows/, research in research/, other texts in docs/, each with a first line that says what it is. "
            "Make an old file better instead of writing a second one about the same thing.")
    return rule + ("\nThe project has already (read what you need before you work it out again):\n" + "\n".join(f"- {r['name']}" + (f": {r['about']}" if r["about"] else "") + time.strftime(" (%Y-%m-%d)", time.localtime(r["at"])) for r in got) if got else "")
