"""The notes that go along ALWAYS: short texts at the start of every new chat, for all projects or for one. Those that go along only when it is about something: lessons.py; both as one list: note_list.py.
All in one file that can be read and changed by hand: config/notes.json. Nothing is scored, aged or added on its own.

One note: id, text, project (its number, or null = all projects), roles (ids of the page Roles; none = at the start of every chat, as "main" does too), on, by (user, model or old memory), added (the day)."""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import threading
from datetime import date
from pathlib import Path

from . import home

LONGEST = 2000          # characters of one note
ROOM = 6000             # characters of all notes together at the start of a chat
HEAD = "Notes the user wants you to keep in mind:"
_lock = threading.RLock()


def file(base: Path) -> Path:
    return home.kept(base) / "notes.json"


# ---------- the file ----------

def _clean(data) -> dict:
    """What a hand-edited file may leave out is filled in. Anything that is not a list of notes is a broken file (ValueError)."""
    if not isinstance(data, dict) or not isinstance(data.get("notes"), list):
        raise ValueError("no list of notes")
    rows, used = [], set()
    top = max([n["id"] for n in data["notes"] if isinstance(n, dict) and type(n.get("id")) is int] + [0])
    for n in data["notes"]:
        if not isinstance(n, dict) or not isinstance(n.get("text"), str):
            raise ValueError("a note without a text")
        number = n.get("id")
        if type(number) is not int or number in used:
            top += 1
            number = top
        used.add(number)
        project = n.get("project")
        if project is not None and type(project) is not int:          # it must not quietly become a note for every project
            raise ValueError("a note with an unknown project")
        rows.append({"id": number, "text": n["text"], "project": project, "on": n.get("on") is not False,
                     "roles": [str(r)[:40] for r in n["roles"]] if isinstance(n.get("roles"), list) else [], "by": str(n.get("by") or "user"), "added": str(n.get("added") or "")})
    last = data.get("last")
    return {"moved": data.get("moved") is True, "sorted": type(data.get("sorted")) is int and data["sorted"] or 0, "last": max(top, last if type(last) is int else 0), "notes": rows}


def _load(base: Path) -> dict:
    """A broken file is put aside under a name of its own, never written over. One that cannot be read now is an error (OSError)."""
    path = file(base)
    try:
        return _clean(json.loads(path.read_text(encoding="utf-8-sig")))
    except FileNotFoundError:
        # A file was put aside and nothing was saved since: the old memories were moved already.
        return {"moved": bool(broken(base)), "last": 0, "notes": []}
    except ValueError as exc:                       # also what is not UTF-8 or not JSON
        count = 1
        while (aside := path.with_name(f"notes.broken-{count}.json")).exists():
            count += 1
        os.rename(path, aside)
        logging.warning("notes: %s, kept as %s", exc, aside)
        return {"moved": True, "last": 0, "notes": []}


def _save(base: Path, data: dict) -> None:
    path = file(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def broken(base: Path) -> list[str]:
    """The files that were put aside because they could not be understood."""
    return sorted(p.name for p in (home.kept(base)).glob("notes.broken-*.json"))


# ---------- the list ----------

def listing(base: Path) -> list[dict]:
    """Every note, oldest first."""
    with _lock:
        return _load(base)["notes"]


def _text(text) -> str:
    text = str(text or "").replace("\r\n", "\n").strip()
    if not text:
        raise ValueError("The note is empty.")
    if len(text) > LONGEST:
        raise ValueError(f"That is too long for a note: {len(text)} characters, at most {LONGEST}.")
    return text


def _find(data: dict, number) -> dict:
    found = next((n for n in data["notes"] if n["id"] == number), None)
    if not found:
        raise ValueError(f"There is no note {number}.")
    return found


def _plain(text: str) -> str:
    """Capitals, spaces and the last full stop do not make another note. Everything else may ("C" and "C++")."""
    return " ".join(text.lower().split()).rstrip(" .") or text


def add(base: Path, text: str, project: int | None = None, by: str = "user", roles=()) -> tuple[dict, bool]:
    """(the note, is it new). The same words for the same project are not saved twice."""
    text = _text(text)
    with _lock:
        data = _load(base)
        same = next((n for n in data["notes"] if n["project"] == project and _plain(n["text"]) == _plain(text)), None)
        if same:
            return same, False
        data["last"] += 1                           # a number is never used again
        note = {"id": data["last"], "text": text, "project": project, "on": True, "roles": list(roles), "by": by, "added": date.today().isoformat()}
        data["notes"].append(note)
        _save(base, data)
        return note, True


def change(base: Path, number: int, **what) -> dict:
    """text, project, roles, on: what is given is changed."""
    with _lock:
        data = _load(base)
        note = _find(data, number)
        if "text" in what:
            text = str(what["text"] or "").replace("\r\n", "\n").strip()
            note["text"] = text if text == note["text"] else _text(text)      # a long old one can still be moved to a project
        if "project" in what:
            note["project"] = what["project"]
        if "roles" in what:
            note["roles"] = list(what["roles"] or [])
        if "on" in what:
            note["on"] = what["on"] is True
        _save(base, data)
        return note


def remove(base: Path, number: int) -> dict:
    with _lock:
        data = _load(base)
        note = _find(data, number)
        data["notes"].remove(note)
        _save(base, data)
        return note


def block(base: Path, project_id: int | None = None) -> str:
    """The notes that are on, for the start of a chat: those for all projects and those for this one. "" = none.
    When they do not all fit, the oldest stay out and the text says so."""
    try:
        rows = [n for n in listing(base) if n["on"] and n["text"].strip() and n["project"] in (None, project_id) and (not n["roles"] or "main" in n["roles"])]
    except OSError as exc:                          # a file that is locked for a moment must not stop a chat
        logging.warning("notes: %s", exc)
        return ""
    lines, room = [], ROOM
    for n in reversed(rows):
        line = "- " + n["text"].strip().replace("\n", "\n  ")
        room -= len(line) + 1
        if room < 0:
            break
        lines.insert(0, line)
    if not rows:
        return ""
    left = len(rows) - len(lines)
    said = [f"({left} older {'note' if left == 1 else 'notes'} left out: no room. The tool note with op list shows them.)"] if left else []
    return "\n".join([HEAD, *lines, *said])


def for_role(base: Path, role: str, project_id: int | None = None) -> str:
    """The notes he gave to this role alone; they go along with its words (role_cards.extras)."""
    try:
        return "\n".join(f"- {n['text'].strip()}" for n in listing(base) if n["on"] and role in n["roles"] and n["project"] in (None, project_id))[:ROOM]
    except OSError as exc:
        logging.warning("notes: %s", exc)
        return ""


# ---------- the model's tool ----------

def unsorted(base: Path) -> list[dict]:
    """Notes for all projects that nobody has looked at yet: are they about one project alone? (core/know.py)"""
    with _lock:
        data = _load(base)
        return [n for n in data["notes"] if n["project"] is None and n["id"] > data.get("sorted", 0)]


def sorted_(base: Path) -> None:
    with _lock:
        data = _load(base)
        _save(base, {**data, "sorted": data["last"]})


def _where(note: dict) -> str:
    return "for all projects" if note["project"] is None else "for this project"


def tool(base: Path, args: dict, project_id: int | None = None) -> str:
    """The tool "note": add, list, remove. The model can remove only what it wrote down itself."""
    op = str(args.get("op") or "").strip().lower()
    if op == "add":
        only = str(args.get("where") or "").strip().lower() == "project"
        if only and project_id is None:
            raise ValueError("Not saved: this chat belongs to no project. Ask the user if the note may count for all projects (where: all).")
        note, new = add(base, args.get("text"), project_id if only else None, "model")
        if not new:
            return (f"Nothing saved: note {note['id']} says this already"
                    + (". It goes along with new chats." if note["on"] else ", but the user has switched it off. Tell the user; it can be switched on again on the Notes page."))
        return (f"Saved as note {note['id']}, {_where(note)}: \"{note['text']}\"\nTell the user in one line what you saved, in these words. "
                "It goes along with every new chat; the user can change it on the Notes page.")
    if op == "list":
        rows = [n for n in listing(base) if n["project"] in (None, project_id)]
        return "\n".join(f"{n['id']}. ({_where(n)}{'' if n['on'] else ', switched off'}{', yours' if n['by'] == 'model' else ''}) {n['text']}" for n in rows) or "There are no notes."
    if op == "remove":
        try:
            number = int(args.get("id"))
        except (TypeError, ValueError):
            raise ValueError("Give id, the number of the note (op list shows them).") from None
        with _lock:
            note = next((n for n in listing(base) if n["id"] == number and n["project"] in (None, project_id)), None)
            if not note:
                raise ValueError(f"There is no note {number} here. op list shows them.")
            if note["by"] != "model":
                raise ValueError(f"Note {number} is not yours. Only the user can remove it, on the Notes page.")
            remove(base, number)
        return f"Removed note {number}: \"{note['text']}\"\nTell the user in one line what you removed."
    raise ValueError("op is add, list or remove.")


# ---------- once: the memories of the older version ----------

_ABOUT_PC = re.compile(r"\bon this (?:pc|computer|machine)\b", re.I)


def move_old(base: Path) -> int:
    """At the first start: what was still active in the old memory table becomes notes. The database is only read.
    Switched off, because old ones hold instructions that no longer fit; only what was learned about working on this PC stays on."""
    from .appdb import file as database
    try:
        with _lock:
            data = _load(base)
            if data["moved"]:
                return 0
            rows = _old_rows(database(base))
            for r in rows:
                about_pc = r["kind"] in ("lesson", "tool_fact") and bool(_ABOUT_PC.search(r["value"]))
                everywhere = r["scope"] == "global" or r["project"] in (None, "memory", "default")
                data["last"] += 1
                data["notes"].append({"id": data["last"], "text": r["value"].strip(), "project": None if everywhere else r["project_id"],
                                      "on": about_pc, "by": "old memory", "added": str(r["created_at"] or "")[:10]})
            data["moved"] = True
            _save(base, data)
            return len(rows)
    except (OSError, sqlite3.Error):                # busy or locked: the next start tries again
        logging.exception("notes: the old memories were not moved")
        return 0


def _old_rows(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    con = sqlite3.connect(path)
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA query_only=ON")
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='memories'").fetchone():
            return []
        return [dict(r) for r in con.execute(
            "SELECT m.kind, m.value, m.scope, m.project_id, m.created_at, p.name AS project FROM memories m LEFT JOIN projects p ON p.id = m.project_id "
            "WHERE m.status='active' AND trim(coalesce(m.value, '')) != '' ORDER BY m.id")]
    finally:
        con.close()
