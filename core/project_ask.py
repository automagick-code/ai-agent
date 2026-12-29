"""A CHAT IS DELETED: AND THE PROJECT THAT WAS BEGUN IN IT? (his word 12-29 00:55: "ask me if I wanted to keep the project or delete everything that it made".) One question, keep or delete, instead of a second way over the page Projects.
Asked only when the project is this chat's alone, stands in the app's own place for projects and was not kept or saved before; else the chat goes and the project stays, as always. A chat with a folder of its own has its own question (chat_folder.py). What goes is done by project_drop.py."""
from __future__ import annotations

from . import chat_folder, home, plan_view, project_drop, projects
from .folder_safe import Unsure

SWITCH = "plan.ask_project"


def _file(base):
    return home.kept(base) / "saved_projects.json"


def saved(base, id_) -> bool:
    return str(id_) in plan_view.load(_file(base), {})


def save(base, id_: int, on: bool) -> None:
    """He keeps it: never asked about again."""
    if not projects.get(id_):
        raise ValueError("There is no such project.")
    with projects._lock:
        rows = {k: v for k, v in plan_view.load(_file(base), {}).items() if k != str(id_)}
        plan_view.save(_file(base), {**rows, str(id_): True} if on else rows)


def look(base, chat: str, access) -> dict | None:
    """What the question says, or None: nothing to ask."""
    p = projects.get(projects._chats(base).get(chat))
    if access.opt(SWITCH) is not True or not p or not p["root_path"] or saved(base, p["id"]):
        return None
    try:
        chat_folder._alone(base, chat, {"project": p["id"], "folder": p["root_path"]})
    except Unsure as exc:
        if "your notes" not in str(exc):              # a note of it goes along and is counted in the question
            return None
    d = project_drop.look(base, p["id"], access)
    return None if d["stays"] and d["stays"] != "it is not there any more" else {**{k: d[k] for k in ("id", "name", "folder", "files", "stays", "notes", "ideas", "cards")}, "chats": len(d["chats"]), "days": access.opt("keep.days")}


def decide(base, chat: str, access, keep: bool, told: dict) -> str:
    now = look(base, chat, access)
    if not now or now["id"] != told.get("id"):
        raise ValueError("Something changed since you looked. Please look again.")
    if keep:
        save(base, now["id"], True)
        return f"{now['name']} stays."
    return project_drop.delete(base, now["id"], access, told)
