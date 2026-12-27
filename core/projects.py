"""Projects: a name and a folder. What a chat learns and the notes that go along with it are filed there.
Nobody is asked which one a chat is about: a file or folder that is named or worked on says it, else the first opened folder does."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from agent_memory import db

from . import home

NOT_REAL = ("memory", "default")     # rows that older versions made for themselves


def listing() -> list[dict]:
    """Real projects, newest first. The database must already be open."""
    with db.conn() as c:
        rows = c.execute("SELECT id, name, root_path FROM projects WHERE name NOT IN (?, ?) AND name NOT LIKE '%(merged into %' AND name NOT LIKE '%(went with its chat)' AND name NOT LIKE '%(taken off the list)' ORDER BY id DESC LIMIT 500",
                         NOT_REAL).fetchall()
    return [dict(r) for r in rows]


def rename(project_id: int, name: str) -> None:
    with db.conn() as c:
        c.execute("UPDATE projects SET name=?, updated_at=? WHERE id=?", (name, db.now(), project_id))


def retire(project_id: int, name: str) -> None:
    """It went into another one: the row stays for old notes and cards, the lists do not show it."""
    with db.conn() as c:
        c.execute("UPDATE projects SET name=?, root_path=NULL, updated_at=? WHERE id=?", (name, db.now(), project_id))


def forget(project_id: int) -> None:
    """Its chat was deleted and its folder is in the trash (core/chat_folder.py)."""
    p = get(project_id)
    if p:
        retire(project_id, f"{p['name']} (went with its chat)")


def get(project_id) -> dict | None:
    return next((p for p in listing() if p["id"] == project_id), None)


def _make(name: str) -> int:
    with db.conn() as c:
        return c.execute("INSERT INTO projects (name, created_at, updated_at) VALUES (?,?,?)", (name, db.now(), db.now())).lastrowid


def find_or_make(name: str, folder: str = "") -> int:
    name = " ".join(str(name).split())[:60]
    if not name or name.lower() in NOT_REAL:
        raise ValueError("Give the project a short name.")
    found = next((p for p in listing() if p["name"].lower() == name.lower()), None)
    project_id = found["id"] if found else _make(name)
    folder = str(folder or "").strip().strip('"')
    if folder and Path(folder).is_dir():
        with db.conn() as c:
            c.execute("UPDATE projects SET root_path=?, updated_at=? WHERE id=?", (folder, db.now(), project_id))
    return project_id


def open_folder(folder: str) -> None:
    """He opened this folder on the Tools page: then it is a project, if it does not lie in one already."""
    path = Path(folder).expanduser().resolve()
    if of_path(path):
        return
    taken = {p["name"].lower() for p in listing()}
    find_or_make(path.name if path.name.lower() not in taken else f"{path.name} ({path.parent})", str(path))


def adopt(*folders) -> None:
    """A project without a folder that is called like one of the agent's own folders ("AI agent" = ai-agent) gets it."""
    plain = lambda name: re.sub(r"[^a-z0-9]", "", str(name).lower())
    for p in listing():
        if not p["root_path"]:
            folder = next((f for f in folders if plain(p["name"]) and plain(p["name"]) == plain(Path(f).name) and Path(f).is_dir()), None)
            if folder:
                with db.conn() as c:
                    c.execute("UPDATE projects SET root_path=?, updated_at=? WHERE id=?", (str(folder), db.now(), p["id"]))


def named_in(message: str, but=()) -> int | None:
    """The one project whose folder holds a file or folder the message names, or None. but: projects that do not count."""
    message = str(message)[:8000]
    names = re.findall(r"(?:[A-Za-z]:)?[\w.\-]*(?:[\\/][\w.\-]+)+|\b[\w\-]+\.[A-Za-z]\w{0,4}\b", message)
    names = [re.sub(r"^(?:\.{1,2}[\\/])+", "", n) for n in names]          # "..\\x" is meant from some folder inside
    words = set(re.findall(r"[\w.\-]{4,}", message))
    found = set()
    for p in listing():
        root = Path(p["root_path"]) if p["root_path"] else None
        if p["id"] in but or not root or not root.is_dir():
            continue
        try:
            inside = [x for x in root.iterdir() if x.is_dir() and not x.name.startswith((".", "_"))][:60]
        except OSError:
            inside = []
        # "the ai-base folder": a telling name (not just "tests" or "docs") of one of its folders, or of the project's own folder
        if any(x.name in words and re.search(r"[-_.\d]", x.name) for x in [root, *inside]):
            found.add(p["id"])
            continue
        for name in names[:60]:
            path = Path(name.rstrip(".").replace("\\", "/"))
            try:
                if path.is_absolute():
                    hit = path.exists() and (path == root or root in path.parents)
                else:
                    hit = ".." not in path.parts and ((root / path).exists() or (len(path.parts) > 1 and any((x / path).exists() for x in inside)))
            except OSError:
                hit = False
            if hit:
                found.add(p["id"])
                break
    return found.pop() if len(found) == 1 else None


def of_path(path) -> dict | None:
    """The project whose folder this path is in; the innermost one when folders lie in each other."""
    path = Path(path)
    fit = [p for p in listing() if p["root_path"] and (path == Path(p["root_path"]) or Path(p["root_path"]) in path.parents)]
    fit = [p for p in fit if not {Path(p["root_path"]) / "trials" / "work", Path(p["root_path"]) / "Projects"} & {path, *path.parents} or Path(p["root_path"]).parent.name == "Projects"]      # a test run lies in the agent's folder, but it is no work on the agent: its tests ran twice for 4 minutes (12-25)
    return max(fit, key=lambda p: len(p["root_path"]), default=None)


_lock = threading.Lock()


def _chats(base: Path) -> dict:
    try:
        data = json.loads((home.kept(base) / "chat_projects.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


class OfChat:
    """The project of one chat. Once it is known it stays."""

    def __init__(self, base: Path, chat_id: str, access) -> None:
        self.base, self.chat_id, self.access = base, chat_id, access
        found = get(_chats(base).get(chat_id))
        self.id = found["id"] if found else None

    def heard(self, message: str) -> None:
        """His message names a file or a folder of a project."""
        if self.id is None:
            self._keep(named_in(message))

    def worked(self, args: dict) -> None:
        """A tool works on a file or in a folder of a project."""
        for text in (args.get("path"), args.get("cwd")):
            if self.id is None and isinstance(text, str) and text.strip():
                try:
                    found = of_path(self.access._full(text))
                except (OSError, ValueError):
                    continue
                self._keep(found and found["id"])

    def _keep(self, project_id) -> None:
        if project_id is not None:
            self._put(project_id)

    def _put(self, project_id) -> None:
        """None = to no project any more."""
        self.id = project_id
        if not self.chat_id:
            return
        with _lock:
            path = home.kept(self.base) / "chat_projects.json"
            rows = {k: v for k, v in {**_chats(self.base), self.chat_id: project_id}.items() if v is not None}
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(list(rows.items())[-500:])), encoding="utf-8")
            tmp.replace(path)

    def number(self) -> int | None:
        found = None if self.id is not None else of_path(self.access.roots[0])
        return self.id if self.id is not None else found and found["id"]

    def folder(self) -> str:
        return str((get(self.number()) or {}).get("root_path") or "")
