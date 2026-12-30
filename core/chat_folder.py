"""A FOLDER FOR A CHAT (his wish, 12-26; a switch, off at first; 12-29 20:17: only where there is something to put in it: an empty one goes at the end of each reply and is there again when the next one begins): a new chat gets a project of its own, named like the chat. What he asked for lies in it, what the model makes only for itself lies in _helpers.
He deletes the chat: its folder goes along to the app's trash, unless he saved the project. What may go is looked at in look(), and only there; not sure = it stays.
Kept in chat_folders.json: chat -> {project, folder, saved}. Only a folder that stands there, made by the app for this one chat, can ever go."""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import home, mine, notes, plan_view, projects, timers, trash, waits
from .folder_safe import Unsure, files_in, link, safe, same, within

HELPERS, SWITCH = "_helpers", "plan.chat_folder"


def _all(base) -> dict:
    return plan_view.load(home.kept(base) / "chat_folders.json", {})


def _put(base, chat: str, row: dict | None) -> None:
    with projects._lock:
        plan_view.save(home.kept(base) / "chat_folders.json", {k: v for k, v in {**_all(base), chat: row}.items() if v})


def of(base, chat: str) -> dict | None:
    return _all(base).get(chat)


def hidden(base, chats, but: str = "") -> set[int]:
    """Projects that belong to one other chat which is still there: they would only fill the list. chats: the ids there are."""
    return {r["project"] for c, r in _all(base).items() if not r.get("saved") and c != but and c in chats}


# ---------- a new chat ----------
def begin(base, access, chat: str, job: str, first: bool, name=None) -> None:
    """Before the work of a new chat begins, after the planner: he named no project and nobody made one. name(): what the model would call it ("" = his first words)."""
    place = home.work(base, access.trial)
    if not first or not chat or chat.startswith(timers.MARK) or not access.opt(SWITCH) or not place or of(base, chat) or projects.get(projects._chats(base).get(chat)):
        return
    if projects.named_in(job, hidden(base, set(_all(base)))) is not None:
        return                                        # it is about a project he has
    named = name() if name else ""
    title = named or " ".join(job.split())
    title = (title if len(title) <= 40 else title[:41].rsplit(" ", 1)[0][:40]).strip(" .,:;") or "chat"
    place.mkdir(parents=True, exist_ok=True)
    title, folder = _free(place.resolve(), title)
    folder.mkdir()
    (folder / HELPERS).mkdir()
    id_ = projects.find_or_make(title, str(folder))
    _put(base, chat, {"project": id_, "folder": str(folder), "saved": False, "title": title, "named": named})
    projects.OfChat(base, chat, None)._keep(id_)


def _free(place: Path, title: str, but: int | None = None) -> tuple[str, Path]:
    """A name no other project has, and a folder that is not there yet."""
    plain, taken, n = re.sub(r"[^\w.-]+", "-", title).strip("-._") or "chat", {p["name"].lower() for p in projects.listing() if p["id"] != but}, 1
    while True:
        more = f"-{n}" if n > 1 else ""
        if f"{title}{more}".lower() not in taken and not os.path.lexists(place / f"{plain}{more}"):
            return f"{title}{more}", place / f"{plain}{more}"
        n += 1


def follow(base, chat: str, name: str, move: bool) -> None:
    """The chat got another name: so does the project that was made for it alone, but not one he named himself. Its folder only while nothing lies in it (move: no reply runs), because paths to it may stand anywhere."""
    row = of(base, chat)
    p = projects.get(row["project"]) if row else None
    if not p or not name or row.get("saved") or p["name"] == name or row.get("title") and p["name"] != row["title"] or not row.get("title") and re.sub(r"[^\w.-]+", "-", p["name"]).strip("-._") != Path(row["folder"]).name:
        return
    old = Path(row["folder"])
    title, folder = _free(old.parent, name[:60], p["id"])
    projects.rename(p["id"], title)
    row = {**row, "title": title}
    if move and not link(old):
        sweep(base, chat)
        if not old.exists():
            (folder / HELPERS).mkdir(parents=True)
            projects.find_or_make(title, str(folder))
            row["folder"] = str(folder)
    _put(base, chat, row)
    sweep(base, chat)


def ready(base, chat: str) -> None:
    """A reply begins: its folder is there, so that everything finds its place."""
    row = of(base, chat)
    if row and not Path(row["folder"]).exists():
        (Path(row["folder"]) / HELPERS).mkdir(parents=True)


def sweep(base, chat: str) -> None:
    """A reply has ended: a folder with nothing in it goes. rmdir only takes empty ones, so nothing can be lost."""
    row = of(base, chat)
    if row:
        for folder in (Path(row["folder"]) / HELPERS, Path(row["folder"])):
            try:
                if not link(folder):
                    folder.rmdir()
            except OSError:                           # something lies in it, or it is not there
                pass


def note(base, chat: str) -> str:
    """For the start of the chat."""
    row = of(base, chat)
    if not row or projects._chats(base).get(chat) != row["project"]:
        return ""
    return (f"\nThis chat has a folder of its own: {row['folder']}. What the user asked for goes there. What you make only for yourself on the way (scripts, tries, downloads, raw data) "
            f"goes into {HELPERS} inside of it, never beside his files.")


# ---------- what may go ----------
def _alone(base, chat: str, row: dict) -> None:
    """Does anything besides this chat hang on it?"""
    id_, folder = row["project"], row["folder"]
    p = projects.get(id_)
    if not p or not same(p["root_path"] or "", folder) or projects._chats(base).get(chat) != id_:
        raise Unsure("it is not the project of this chat any more")
    also = [*plan_view.load(home.kept(base) / "project_uses.json", {}).values(), *plan_view.load(home.kept(base) / "chat_also.json", {}).values()]
    if any(i == id_ and c != chat for c, i in projects._chats(base).items()) or any(id_ in ids for ids in also) or any(c != chat and same(r["folder"], folder) for c, r in _all(base).items()):
        raise Unsure("another chat or project uses it too")
    if any(e.get("folder") and within(e["folder"], folder) or folder.lower() in str(e.get("workflow") or e.get("command") or "").lower() for e in timers.rows(base)) \
            or any(e["chat"] != chat and (within(e.get("folder") or "", folder) or within(e.get("file") or "", folder)) for e in waits.rows(base)):
        raise Unsure("a timer or another chat's step needs it")
    if any(n.get("project") == id_ for n in notes.listing(base)):
        raise Unsure("one of your notes belongs to it")


def look(base, chat: str, access) -> dict:
    """What would go with this chat. goes: all, helpers, nothing. files, results (names), strange (files the app does not know), why it stays."""
    row = of(base, chat)
    if not row:
        return {"own": False, "goes": "nothing"}
    folder = Path(row["folder"])
    out = {"own": True, "folder": str(folder), "saved": bool(row.get("saved")), "goes": "nothing", "files": 0, "helpers": 0, "results": [], "strange": [], "why": "", "days": access.opt("keep.days")}
    try:
        if row.get("saved"):
            raise Unsure("you saved this project")
        safe(base, folder, access)
        _alone(base, chat, row)
        if not folder.is_dir():
            return {**out, "goes": "all"}
        files, made = [f for f in files_in(folder) if not same(f, folder / "PLAN.md")], {os.path.normcase(p) for p in mine.load(base)}
        inside = [f for f in files if within(f, folder / HELPERS)]
        rest = [f for f in files if f not in set(inside)]
        odd = lambda rows: [f.relative_to(folder).as_posix() for f in rows if os.path.normcase(str(f)) not in made]      # noqa: E731
        out.update(files=len(files), helpers=len(inside), results=[f.relative_to(folder).as_posix() for f in rest], strange=odd(inside) + odd(rest))
        out["goes"] = "all" if not out["strange"] else "helpers" if inside and not odd(inside) else "nothing"
        out["why"] = f"the app does not know who made: {', '.join(out['strange'][:5])}{' ...' if len(out['strange']) > 5 else ''}" if out["strange"] else ""
    except Unsure as exc:
        out["why"] = str(exc)
    except OSError as exc:
        out.update(goes="nothing", why=f"it could not be looked at ({exc.strerror or exc})")
    return out


# ---------- he decides ----------
def save(base, chat: str, saved: bool) -> None:
    row = of(base, chat)
    if not row:
        raise ValueError("This chat has no folder of its own.")
    _put(base, chat, {**row, "saved": saved})


def _trash(base, path: Path) -> None:
    if not trash._same_disk(path, home.kept(base)):       # over to another disk it would be copied and then taken away: half of it could stay
        raise ValueError(f"{path} stays: it is on another disk than the app's trash.")
    try:
        trash.put(base, path)
    except OSError as exc:
        raise ValueError(f"{path} stays: something in it is in use ({exc.strerror or exc}). Close it and try again.") from None


def leave(base, chat: str, access, keep: bool, told: dict) -> str:
    """The chat is deleted. told: what he was shown (goes, files); when it is not like that any more, nothing goes."""
    now = look(base, chat, access)
    if not now["own"]:
        return ""
    if not keep and (now["goes"], now.get("files")) != (told.get("goes"), told.get("files")):
        raise ValueError("The folder has changed in the meantime. Please look again.")
    folder = Path(now["folder"])
    if keep or now["goes"] != "all":
        if not keep and now["goes"] == "helpers":
            _trash(base, folder / HELPERS)
        save(base, chat, True)                        # it stays: so it stands in the list of projects from now on
        return f"The folder stays: {folder}"
    if folder.is_dir():
        _trash(base, folder)
    row = of(base, chat)
    projects.forget(row["project"])
    projects.OfChat(base, chat, None)._put(None)
    _put(base, chat, None)
    return f"In the app's trash: {folder}"


def helpers(base, project_id, access, clean: bool = False) -> dict:
    """The helper files of any project in the app's own place: how many, and may they go? clean: they go to the trash."""
    p = projects.get(project_id)
    out = {"files": 0, "why": ""}
    if not p or not p["root_path"] or not (top := Path(p["root_path"]) / HELPERS).is_dir():
        return out
    try:
        safe(base, Path(p["root_path"]), access)
        if link(top):
            raise Unsure("it is a link to another place")
        files, made = files_in(top), {os.path.normcase(x) for x in mine.load(base)}
        out["files"] = len(files)
        strange = [f.name for f in files if os.path.normcase(str(f)) not in made]
        if strange:
            raise Unsure(f"the app does not know who made: {', '.join(strange[:5])}")
    except Unsure as exc:
        out["why"] = str(exc)
    except OSError as exc:
        out["why"] = f"it could not be looked at ({exc.strerror or exc})"
    if clean:
        if out["why"]:
            raise ValueError(f"The helper files stay: {out['why']}.")
        _trash(base, top)
        out["files"] = 0
    return out
