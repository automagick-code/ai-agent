"""Remembers notes, rules, preferences, lessons and what is known about tools."""
from __future__ import annotations

import re
from pathlib import Path

from agent_memory import db

from . import memo
from .store import JsonStore

SHOW = 6
KIND = {"notes": "constraint", "lessons": "lesson", "findings": "project_fact",
        "preferences": "preference", "tools": "tool_fact",
        "working": "file_reference"}      # how each list is filed in memory


def _store(base: Path) -> JsonStore:
    return JsonStore(base / "config" / "agent_state.json", {"lessons": []})


def _migrate(base: Path) -> None:
    """Older versions kept notes and lessons in a JSON file: move them into memory once."""
    data = _store(base).load()
    moved = {}
    for kind in KIND:
        if data.get(kind):
            for text in data[kind]:
                memo.add(base, KIND[kind], text)
            moved[kind] = []
    if moved:
        _store(base).update(**moved)


def get(base: Path) -> dict:
    _migrate(base)
    data = _store(base).load()
    lists = {kind: [m["value"] for m in memo.items(base, KIND[kind])] for kind in KIND}
    return dict(lists, off=data.get("off") or [], pins=data.get("pins") or [])


def _clear_junk(base: Path) -> None:
    """Once: put away the old task-by-task findings (archived, pinned ones stay) and the stale plan."""
    data = _store(base).load()
    if data.get("junk_cleared"):
        return
    pins = set(data.get("pins") or [])
    for item in memo.items(base, KIND["findings"]):
        if item["value"] not in pins:
            memo.remove(item["id"])
    _store(base).update(junk_cleared=True, plan="")


def _clear_command_dumps(base: Path) -> None:
    """Once: archive the old automatic "this failed, this worked" lessons."""
    if _store(base).load().get("dumps_cleared"):
        return
    for item in memo.items(base, KIND["lessons"]):
        if item["value"].startswith("`") and "This worked: `" in item["value"]:
            memo.remove(item["id"])
    _store(base).update(dumps_cleared=True)


def ensure_notes(base: Path, project) -> None:
    """The first time, write down what "ai agent" means. After that the user owns the list."""
    _clear_junk(base)
    _clear_command_dumps(base)
    data = _store(base).load()
    if data.get("notes") is None:
        memo.add(base, KIND["notes"], f'"ai agent" means the project folder {project}')
        _store(base).update(notes=[])


WHERE = {"preference": "preferences", "tool": "tools", "project": "findings", "rule": "notes", "lesson": "lessons"}


def remember(base: Path, args: dict) -> str:
    """The remember tool: file it in its category and retire what it replaces."""
    text, where = str(args.get("text", "")), WHERE.get(str(args.get("kind", "")).lower(), "notes")
    tool = str(args.get("tool") or "").strip()
    if where == "tools":
        if not tool:
            where = "notes"
        elif not text.startswith(tool + ":"):
            text = f"{tool}: {text}"
    old = " ".join(str(args.get("replaces") or "").lower().split())
    replaced = 0
    if len(old) >= 6:
        _migrate(base)
        for kind in KIND.values():
            for item in memo.items(base, kind):
                if old in item["value"].lower():
                    memo.supersede(item["id"])
                    replaced += 1
    add_note(base, text, args.get("reason", ""), where)
    return "Remembered." + (f" Marked {replaced} older entry as replaced." if replaced else "")


def with_tool_facts(base: Path, specs: list[dict]) -> list[dict]:
    """What is known about a tool travels with that tool, and only with it."""
    data = get(base)
    facts = [x for x in data["tools"] if x not in data["off"]]
    out = []
    for spec in specs:
        name = spec["function"]["name"]
        known = [x[len(name) + 1:].strip() for x in facts if x.startswith((name + ":", name + " "))][-6:]
        if known:
            function = dict(spec["function"])
            function["description"] += " Learned: " + " | ".join(known)
            spec = dict(spec, function=function)
        out.append(spec)
    return out


def add_note(base: Path, text: str, reason: str = "", where: str = "notes") -> str:
    text = " ".join(str(text).split())[:300]
    if not text:
        raise ValueError("Nothing to remember.")
    reason = " ".join(str(reason or "").split())[:200]
    if reason:
        text += f" (why: {reason})"
    _migrate(base)
    from . import items
    said = items.apply(base, {"op": "add", "type": items.NAME[KIND[where]], "text": text, "keep": "project", "source": "user"},
                       None, items.keep_both)
    return said if said.startswith("Already") else "Remembered."


def delete(base: Path, kind: str, index: int) -> None:
    if kind not in KIND:
        raise ValueError("Unknown list.")
    _migrate(base)
    found = memo.items(base, KIND[kind])
    if 0 <= index < len(found):
        memo.remove(found[index]["id"])


def edit(base: Path, kind: str, index: int, text: str) -> None:
    text = " ".join(str(text).split())[:500]
    found = memo.items(base, KIND.get(kind, ""))
    if not text or not 0 <= index < len(found):
        raise ValueError("Nothing to change.")
    old = found[index]["value"]
    memo.remove(found[index]["id"])
    memo.add(base, KIND[kind], text, found[index]["project_id"], found[index]["scope"])
    data = _store(base).load()
    for flag in ("off", "pins"):                      # ticks follow the new wording
        _store(base).update(**{flag: [text if x == old else x for x in data.get(flag) or []]})


def _flag(base: Path, name: str, text: str, on: bool) -> None:
    rest = [x for x in get(base)[name] if x != text]
    _store(base).update(**{name: rest + [text] if on else rest})


def toggle(base: Path, text: str, on: bool) -> None:
    """A switched-off note or lesson is kept but not sent to the model."""
    _flag(base, "off", text, not on)


def pin(base: Path, text: str, on: bool) -> None:
    """A pinned entry is always sent and never cleaned up."""
    _flag(base, "pins", text, on)


def cleanup(base: Path, apply: bool) -> list[str]:
    """Repeats, and old unpinned lessons and findings. Returns them; removes them when apply."""
    pins, doomed = set(get(base)["pins"]), []
    for kind, keep in (("notes", None), ("lessons", 20), ("findings", 30)):
        seen, kept = set(), {}                                     # counted per project
        for item in reversed(memo.items(base, KIND[kind])):        # newest first
            where = item["project_id"]
            same = (where, " ".join(re.findall(r"\w+", item["value"].lower())))
            if item["value"] not in pins and (same in seen or (keep is not None and kept.get(where, 0) >= keep)):
                doomed.append(item)
            else:
                kept[where] = kept.get(where, 0) + 1
            seen.add(same)
    from . import items
    with db.conn() as c:                                       # the same thing said twice, whatever its type
        rows = [dict(r) for r in c.execute("SELECT * FROM memories WHERE status='active'") if r["value"] not in pins]
    gone = {d["id"] for d in doomed}
    twice = items.copies([r for r in rows if r["id"] not in gone])
    doomed += [dict(r, value=f"#{r['id']} {r['value']}  (#{twice[r['id']]} says the same)") for r in rows if r["id"] in twice]
    from . import grounded, keeping, projects
    moves = []
    for r in rows:                                             # what the model saved and should not have
        if r["id"] in gone or r["id"] in twice or r["scope"] not in ("project", "global") or keeping.yours(r):
            continue
        project = projects.get(r["project_id"]) or {}
        bad = grounded.invented(r["value"], project.get("root_path"))
        why = (f"names what does not exist: {', '.join(bad[:3])}" if bad else "only says how one job went" if keeping.result(r["value"])
               else "about the app's own tools" if r["kind"] != "tool_fact" and keeping.own_tools(r["value"]) else "")
        if why:
            doomed.append(dict(r, value=f"#{r['id']} {r['value']}  ({why})"))
        elif r["scope"] == "global" and project and keeping.level(r["kind"], "always", r["value"], project.get("root_path") or "", project["name"])[0] == "project":
            moves.append(dict(r, value=f"MOVE, not removed: #{r['id']} {r['value']}  (only true for project {project['name']})"))
    if apply:
        for item in doomed:
            memo.remove(item["id"])
        with db.conn() as c:
            for item in moves:
                c.execute("UPDATE memories SET scope='project', updated_at=? WHERE id=?", (db.now(), item["id"]))
    doomed += moves
    return [d["value"] for d in doomed]


def note(base: Path, job: str | None = None, project_id: int | None = None, most: int | None = None) -> str:
    """Standing notes are always sent. With a job, only the lessons that match it.
    With a project (0 = none), what belongs to other projects is left out.
    most: plan mode. Only wishes, rules and pinned ones, newest first, up to this many characters; the rest is found when it fits."""
    data = get(base)
    off = set(data["off"])
    if project_id is not None:
        bucket = memo.open_db(base)
        for name, kind in KIND.items():
            data[name] = [m["value"] for m in memo.items(base, kind) if memo.visible(m, bucket, project_id)]
    notes = [x for x in data["notes"] if x not in off]
    lessons = [x for x in data["lessons"] if x not in off]
    pinned = [x for x in data["lessons"] + data["findings"] if x in data["pins"] and x not in off]
    lessons = lessons[-SHOW:] if job is None else memo.related(lessons, job, SHOW)
    lessons = [x for x in lessons if x not in pinned]
    if most is not None:
        lessons, room = [], most
        for group in (pinned, data["preferences"], notes):
            for x in [x for x in reversed(group) if x not in off]:
                room -= len(x) + 8
                if room < 0 and x not in pinned:
                    off.add(x)
        notes = [x for x in notes if x not in off]
    text = ""
    number = {m["value"]: f"#{m['id']} " for kind in ("notes", "preferences") for m in memo.items(base, KIND[kind])}
    liked = [x for x in data["preferences"] if x not in off]
    going = set(liked[-20:] + notes[-20:] + lessons + pinned)
    from . import items
    items.sent(m["id"] for kind in KIND.values() for m in memo.items(base, kind) if m["value"] in going)
    if liked:
        text += "\nThe user's preferences:\n" + "\n".join("- " + number.get(x, "") + x for x in liked[-20:])
    if notes:
        text += "\nThings to remember:\n" + "\n".join("- " + number.get(x, "") + x for x in notes[-20:])
    if lessons:
        text += "\nLessons from earlier commands:\n" + "\n".join("- " + x for x in lessons)
    if pinned:
        text += "\nPinned:\n" + "\n".join("- " + x for x in pinned)
    return text
