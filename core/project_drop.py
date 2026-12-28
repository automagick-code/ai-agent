"""TAKING A PROJECT AWAY (his word 12-27 07:38). Two ways: HIDE (off the list, everything stays, "Show again" brings it back) or DELETE with everything the app keeps for it: its chats, sheet, roadmap, tool cards, notes, and its folder.
The folder only when it is one the app made in its own place for projects (folder_safe.py); a folder he chose elsewhere is never touched, and he is told so before. It goes to the app's trash; chats are gone for good."""
from __future__ import annotations

import json
from pathlib import Path

from . import cards, db, folder_safe, home, notes, plan_view, projects, roadmap, sheet, storage, trash

OFF = " (taken off the list)"


def _file(base) -> Path:
    return Path(base) / "config" / "hidden_projects.json"


def _folders(base) -> dict:
    try:
        data = json.loads(_file(base).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(base, data: dict) -> None:
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)


def _one(id_) -> dict:
    p = projects.get(int(id_ or 0))
    if not p:
        raise ValueError("There is no such project.")
    return p


def _cards(id_: int) -> list[dict]:
    """Only its own: cards.every() gives those for every project too."""
    return [c for c in cards.every(id_) if c["project_id"] == id_]


def look(base, id_, access) -> dict:
    """What would go, for the question."""
    row = next((r for r in hidden(base) if r["id"] == int(id_ or 0)), None)      # a hidden one: its folder is written down in our own list
    p = {**row, "root_path": row["folder"]} if row else _one(id_)
    folder, why, files = Path(p["root_path"]) if p["root_path"] else None, "", 0
    if folder:
        try:
            if not folder.is_dir():
                raise folder_safe.Unsure("it is not there any more")
            folder_safe.safe(base, folder, access)
            if inner := next((q for q in projects.listing() if q["id"] != p["id"] and q["root_path"] and folder_safe.within(q["root_path"], folder)), None):
                raise folder_safe.Unsure(f"the project {inner['name']} stands in it")
            files = len(folder_safe.files_in(folder))
        except (folder_safe.Unsure, OSError) as exc:
            why = str(exc)
    chats = [c for c, i in projects._chats(base).items() if i == p["id"]]
    titles = {str(c["id"]): str(c.get("title") or "Chat")[:80] for c, _old in storage._all(base)}
    return {"id": p["id"], "name": p["name"], "folder": str(folder or ""), "stays": why, "files": files, "chats": [{"id": c, "title": titles[c]} for c in chats if c in titles],
            "ideas": len(roadmap.items(base, p["id"])), "notes": sum(n.get("project") == p["id"] for n in notes.listing(base)), "cards": len(_cards(p["id"]))}


def hide(base, id_) -> str:
    p = _one(id_)
    _keep(base, {**_folders(base), str(p["id"]): p["root_path"] or ""})
    projects.retire(p["id"], p["name"] + OFF)
    return f"{p['name']} is hidden. It stands at the bottom of this page, \"Hidden\"."


def hidden(base) -> list[dict]:
    with db.conn() as c:
        rows = c.execute("SELECT id, name FROM projects WHERE name LIKE ? ORDER BY id DESC LIMIT 200", ("%" + OFF,)).fetchall()
    folders = _folders(base)
    return [{"id": r["id"], "name": r["name"][:-len(OFF)], "folder": folders.get(str(r["id"]), "")} for r in rows]


def show(base, id_) -> str:
    row = next((r for r in hidden(base) if r["id"] == int(id_ or 0)), None)
    if not row:
        raise ValueError("There is no such project.")
    if row["folder"] and any(folder_safe.same(p["root_path"] or "", row["folder"]) for p in projects.listing()):
        raise ValueError("Another project on the list has this folder now.")
    projects.rename(row["id"], row["name"])
    if row["folder"]:
        with db.conn() as c:
            c.execute("UPDATE projects SET root_path=? WHERE id=?", (row["folder"], row["id"]))
    _keep(base, {k: v for k, v in _folders(base).items() if k != str(row["id"])})
    return f"{row['name']} is on the list again."


def delete(base, id_, access, told: dict, busy=()) -> str:
    """told: what look() had shown him; more than that is never deleted."""
    now = look(base, id_, access)
    if {c["id"] for c in now["chats"]} & {str(b) for b in busy}:
        raise ValueError("The model is working in a chat of this project. Stop it first.")
    if now["files"] != told.get("files") or len(now["chats"]) != told.get("chats") or now["stays"] != told.get("stays"):
        raise ValueError("Something changed since you looked. Please look again.")
    gone_folder = bool(now["folder"] and not now["stays"])
    if gone_folder:                                   # first what can fail: a file of it is open
        try:
            trash.put(Path(base), Path(now["folder"]))
        except OSError as exc:
            raise ValueError(f"Its folder is in use, so nothing was deleted. Close what uses it and try again. ({exc})") from exc
    n = storage.drop_chats(base, [c["id"] for c in now["chats"]], "", busy)
    for card in _cards(now["id"]):
        cards.remove(card["id"])
    for note in notes.listing(base):
        if note.get("project") == now["id"]:
            notes.remove(base, note["id"])
    with plan_view._lock:
        data = roadmap._all(base)
        if data["projects"].pop(str(now["id"]), None) is not None:
            plan_view.save(roadmap._file(base), data)
    sheet.open_db(base)
    with db.conn() as c:
        c.execute("DELETE FROM project_sheets WHERE project_id=?", (now["id"],))
    _keep(base, {k: v for k, v in _folders(base).items() if k != str(now["id"])})
    projects.retire(now["id"], f"{now['name']} (went with its chat)")
    return f"{now['name']} is deleted" + (f", with {n} chat{'s' if n != 1 else ''}" if n else "") + (". Its folder is in the app's trash." if gone_folder else f". Its folder stays, because {now['stays']}." if now["folder"] else ".")
