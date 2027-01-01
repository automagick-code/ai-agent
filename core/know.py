"""WHAT IS KNOWN ABOUT ONE PROJECT stands with the project and goes with it (his word 01-01 13:47): notes (always told at the start of its chats) and lessons (told only when a job fits). Here: old notes that are about one project move to it, once."""
from __future__ import annotations

import re
from pathlib import Path

from . import grants, lessons, notes

SMALL = {"the", "a", "an", "of", "for", "and", "my", "new", "project"}


def _names(text: str, name: str) -> bool:
    """The note speaks of the project by its name: all words of it that say something, and at least two of them."""
    words = {w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in SMALL}
    have = set(re.findall(r"[a-z0-9]+", text.lower()))
    return len(words) >= 2 and words <= have


def adopt(base, projects: list[dict]) -> int:
    """projects: {id, name, root_path}. Once for each note: when he sends one back to all projects, it stays there."""
    rows, n = notes.unsorted(base), 0
    for note in rows:
        hits = [p for p in projects if p.get("root_path") and (_names(note["text"], p["name"]) or str(p["root_path"]).lower() in note["text"].lower())]
        if not hits:
            files = {f.lower() for f in lessons._FILE.findall(note["text"])}
            hits = [p for p in projects if files and p.get("root_path") and Path(p["root_path"]).is_dir() and len(files & {x.name.lower() for _n, x in zip(range(20_000), Path(p["root_path"]).rglob("*"))}) >= min(2, len(files))]
        if len(hits) == 1:
            notes.change(base, note["id"], project=hits[0]["id"])
            n += 1
    if rows:
        notes.sorted_(base)
    return n


def of(base, project: int) -> dict:
    """{notes, lessons} of this project alone."""
    return {"notes": [x for x in notes.listing(base) if x["project"] == project], "lessons": [x for x in lessons.view(base) if x.get("project") == project]}


def drop(base, project: int) -> int:
    now = of(base, project)
    grants.drop_project(base, project)
    for x in now["notes"]:
        notes.remove(base, x["id"])
    for x in now["lessons"]:
        lessons.change(base, x["id"], drop=True)
    return len(now["notes"]) + len(now["lessons"])
