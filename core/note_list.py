"""ONE LIST "NOTES" (his word 01-01 13:59): what he wrote down and what the model learned are one thing. Each note goes along always, or only when his message is about something ("when").
Behind it stand two files, because the two kinds live differently: notes.py (always; config/notes.json) and lessons.py (only when it fits; counted, proposals wait for his Keep). Here they have one form and one number: "7" and, with a when, "w7".
A note that gets a when, or loses it, moves from one file to the other and has another number then."""
from __future__ import annotations

from . import lessons, notes

ALL = "all"


def _always(n: dict) -> dict:
    return {"id": str(n["id"]), "text": n["text"], "when": "", "topic": "", "project": n["project"], "roles": n["roles"], "on": n["on"], "by": n["by"], "added": n["added"], "waits": False}


def _sometimes(r: dict) -> dict:
    import time
    return {"id": f"w{r['id']}", "text": r["text"], "when": r["when"], "topic": r["topic"], "project": r.get("project"), "roles": [], "on": r.get("on") is not False, "by": "user" if r["by"] == "you" else "model", "added": time.strftime("%Y-%m-%d", time.localtime(r["at"])),
            "waits": bool(r.get("waits")), "old": r.get("old") or "", "weak": bool(r.get("weak")), "idle": bool(r.get("idle")), "used": r.get("used", 0), "wrong": r.get("wrong", 0)}


def view(base, project=ALL) -> list[dict]:
    """The proposals first, then the newest. project: a number, None = those for every project, "all" = all of them."""
    rows = [*map(_sometimes, lessons.view(base)), *map(_always, reversed(notes.listing(base)))]
    rows = [r for r in rows if project == ALL or r["project"] == project]
    return sorted(rows, key=lambda r: (not r["waits"], [-ord(c) for c in r["added"]]))


def _split(id_) -> tuple[bool, int]:
    """(has it a when, its number in that file)"""
    text = str(id_ or "").strip().lower()
    try:
        return text.startswith("w"), int(text.removeprefix("w"))
    except ValueError:
        raise ValueError("Give id, the number of the note (op list shows them).") from None


def get(base, id_) -> dict:
    sometimes, number = _split(id_)
    found = next((r for r in view(base) if r["id"] == f"{'w' if sometimes else ''}{number}"), None)
    if not found:
        raise ValueError(f"There is no note {id_}.")
    return found


def _topic(base, text: str) -> str:
    """The name of a note with a when: its first words. Never one that is there, because the same name would take its place."""
    there = {lessons._topic(r["topic"]) for r in lessons.rows(base)}
    first = " ".join(str(text).split()[:8])[:70]
    return next(t for n in range(1, 999) if lessons._topic(t := first if n == 1 else f"{first} {n}") not in there)


def add(base, text, when="", project=None, roles=(), by: str = "user") -> tuple[dict, bool]:
    """(the note, is it new)"""
    if str(when or "").strip():
        same = next((r for r in view(base, project) if r["when"] and notes._plain(r["text"]) == notes._plain(str(text or "").strip())), None)
        if same:
            return same, False
        row = lessons.put(base, _topic(base, text), when, text, "you" if by == "user" else "the model", project=project)
        return get(base, f"w{row['id']}"), True
    note, new = notes.add(base, text, project, by, roles)
    return _always(note), new


def change(base, id_, **what) -> dict:
    """text, when, project, roles, on, keep: what is given is changed. keep: his yes to a proposal."""
    now, (sometimes, number) = get(base, id_), _split(id_)
    when = str(what.get("when", now["when"]) or "").strip()
    if "when" in what and when and not lessons._words(when):
        raise ValueError("Say what it is about: a few words that stand in such a message.")
    if bool(when) != sometimes:                       # into the other file; first the new one, so that nothing is lost when that is refused
        text = what.get("text", now["text"])
        new, fresh = add(base, text, when, what.get("project", now["project"]), what.get("roles", now["roles"]) if not when else (), now["by"])
        if not fresh:
            raise ValueError(f"Note {new['id']} says this already.")
        if what.get("on", now["on"]) is not True:
            new = change(base, new["id"], on=False)
        remove(base, id_)
        return new
    if not sometimes:
        return _always(notes.change(base, number, **{k: what[k] for k in ("text", "project", "roles", "on") if k in what}))
    if now["waits"] and {"text", "when"} & set(what):      # he put it right: that is his yes
        lessons.change(base, number, keep=True)
    if {"text", "when"} & set(what):
        lessons.put(base, now["topic"], when, what.get("text", now["text"]), "you", id_=number)
    if "project" in what and what["project"] != now["project"]:
        lessons.change(base, number, project=what["project"])
    if what.get("keep") is True:
        lessons.change(base, number, keep=True)
    if "on" in what:
        lessons.change(base, number, on=what["on"] is True)
    return get(base, id_)


def remove(base, id_) -> None:
    sometimes, number = _split(id_)
    if sometimes:
        lessons.change(base, number, drop=True)
    else:
        notes.remove(base, number)


# ---------- the model's tool "note" ----------

def _said(n: dict) -> str:
    about = [f"only when it is about: {n['when']}" if n["when"] else "always", "for all projects" if n["project"] is None else "for this project", *(["switched off"] if not n["on"] else []), *(["yours"] if n["by"] == "model" else [])]
    return f"{n['id']}. ({', '.join(about)}) {n['text']}"


def tool(base, args: dict, project=None) -> str:
    """add, list, remove. The model changes and removes only what it wrote itself. A note with a when goes to lessons.py, which refuses a second one about the same thing."""
    op, where = str(args.get("op") or "").strip().lower(), str(args.get("where") or "").strip().lower()
    here = [n for n in view(base) if n["project"] in (None, project) and not n["waits"]]
    if op == "list":
        return "\n".join(map(_said, here)) or "There are no notes."
    if op == "add":
        when, id_ = str(args.get("when") or "").strip(), args.get("id")
        if where == "project" and project is None:
            raise ValueError("Not saved: this chat belongs to no project. Ask the user if the note may count for all projects (where: all).")
        if id_:
            mine = _mine(here, id_)
            note = change(base, mine["id"], text=args.get("text"), **({"when": when} if when else {}))
            return f"Changed note {note['id']}: \"{note['text']}\"\nTell the user in one line what it says now."
        if when:                                      # about the files of a project it usually is, so it stays there unless he wants it everywhere
            return lessons.tool(base, {**args, "op": "keep", "topic": args.get("topic") or _topic(base, args.get("text") or "note"), "everywhere": where == "all"}, project)
        return notes.tool(base, args, project)
    if op == "remove":
        mine = _mine(here, args.get("id"))
        remove(base, mine["id"])
        return f"Removed note {mine['id']}: \"{mine['text']}\"\nTell the user in one line what you removed."
    raise ValueError("op is add, list or remove.")


def _mine(here: list[dict], id_) -> dict:
    sometimes, number = _split(id_)
    note = next((n for n in here if n["id"] == f"{'w' if sometimes else ''}{number}"), None)
    if not note:
        raise ValueError(f"There is no note {id_} here. op list shows them.")
    if note["by"] != "model":
        raise ValueError(f"Note {id_} is not yours. Only the user can change or remove it, on the Notes page.")
    return note
