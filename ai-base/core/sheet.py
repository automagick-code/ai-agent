"""The project sheet: what a new colleague would need to know on the first day. Made once per project: the app gathers what can be
gathered without the model, the model fills in a fixed form, commands are tried, and the result goes along with every chat there."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from agent_memory import db

from . import cards, checks, items, memo, textfile, toolbox

_SKIP = textfile.SKIP | {"venv", ".venv", "dist", "build", ".idea", ".vscode"}


def open_db(base: Path) -> None:
    memo.open_db(base)
    with db.conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS project_sheets (project_id INTEGER PRIMARY KEY, root TEXT, data TEXT, text TEXT, by_hand INTEGER DEFAULT 0, "
                  "files TEXT, created_at TEXT, updated_at TEXT)")


def get(base: Path, project_id) -> dict | None:
    open_db(base)
    with db.conn() as c:
        row = c.execute("SELECT * FROM project_sheets WHERE project_id=?", (project_id,)).fetchone()
    return dict(row, data=json.loads(row["data"]), files=json.loads(row["files"] or "{}")) if row else None


# ---------- what the app finds by itself ----------

def _tree(root: Path, most: int = 160) -> str:
    out: list[str] = []

    def walk(folder: Path, depth: int) -> None:
        try:
            inner = sorted(folder.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            return
        names = [p.name for p in inner if p.is_file()]
        for p in inner:
            if len(out) >= most:
                return
            if p.is_dir():
                if p.name in _SKIP or p.name.startswith("."):
                    continue
                out.append("  " * depth + p.name + "/")
                if depth < 2:
                    walk(p, depth + 1)
        if names:
            out.append("  " * depth + ", ".join(names[:25]) + (f" ... ({len(names)} files)" if len(names) > 25 else ""))

    walk(root, 0)
    return "\n".join(out)


def _read(path: Path, limit: int) -> str:
    try:
        return textfile.load(path)[0][:limit]
    except (OSError, ValueError):
        return ""


def _git(root: Path) -> str:
    if not (root / ".git").exists() or not shutil.which("git"):
        return ""
    try:
        done = subprocess.run(["git", "log", "-8", "--format=%ad %s", "--date=short"], cwd=root, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=15, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "\n".join(x[:200] for x in done.stdout.splitlines())
    except (OSError, subprocess.TimeoutExpired):
        return ""


def collect(base: Path, root: Path, project_id, room: int) -> str:
    """Everything the model needs to fill in the form, at most room characters."""
    parts = [f"Folder: {root}", "Files:\n" + _tree(root)]
    for name in sorted(os.listdir(root)):
        if re.fullmatch(r"(readme|agents|contributing|claude)(\.\w+)?", name, re.I):
            parts.append(f"--- {name} ---\n{_read(root / name, 3500)}")
    for name in ("package.json", "pyproject.toml", "requirements.txt", "Makefile", "Cargo.toml", "go.mod", "docker-compose.yml"):
        if (root / name).is_file():
            parts.append(f"--- {name} ---\n{_read(root / name, 1800)}")
    try:
        from .code import codemap, index
        graph = index.load(base, root)
        if graph.files:
            parts.append("Most used code:\n" + codemap.make(graph, size=4500))
    except Exception:
        pass
    found = checks.find_tests(root / "x", root)
    if found:
        parts.append(f"Tests were found in {found[1]}, they belong to {found[0]}, written for {checks._how(*found)}.")
    if _git(root):
        parts.append("Last changes:\n" + _git(root))
    with db.conn() as c:
        rows = c.execute("SELECT * FROM memories WHERE status='active' AND project_id=? AND scope IN ('project','global') ORDER BY confidence DESC, id DESC LIMIT 25",
                         (project_id,)).fetchall()
    if rows:
        parts.append("Already saved about it (may be out of date):\n" + "\n".join(items.line(dict(r))[:400] for r in rows))
    out, used = [], 0
    for part in parts:
        part = part[:max(room - used, 0)]
        used += len(part)
        out += [part] if part else []
    return "\n\n".join(out)


# ---------- the form ----------

def _form(most: int) -> dict:
    text, some = {"type": "string"}, {"type": "array", "maxItems": 8, "items": {"type": "string"}}
    return {"type": "object", "required": ["what", "starts", "parts", "run", "test", "test_folder", "important", "careful", "questions"], "properties": {
        "what": text, "starts": text, "parts": some, "run": text, "test": text, "test_folder": text,
        "important": {"type": "array", "maxItems": max(most, 1), "items": {"type": "object", "required": ["path", "why"], "properties": {"path": text, "why": text}}},
        "careful": some, "questions": some}}


ASK = """Make the sheet a new colleague gets on the first day in this project. Use only what is below; leave a field empty when it is not there. Plain short sentences, exact names and paths.

what: what this project is and does, 2-4 sentences.
starts: where it starts and how the main parts hang together.
parts: the folders or modules that matter, each "name: what it is for".
run: the exact command that starts it, or "".
test: the exact command that runs its tests, or "".
test_folder: the folder it must be run in, from the project's folder; "" = the project's folder itself.
important: at most {most} files that matter most, path from the project's folder, and why. Files whose loss would hurt: data, settings, the core of the code.
careful: what must not be touched or goes wrong easily.
questions: what you would have to ask the user.

{found}"""


def make(base: Path, project: dict, ask, opt, ctx: int | None = None, run=None) -> dict:
    """Builds and saves it. run(command, folder) -> (worked, what it said); None = do not try."""
    open_db(base)
    root = Path(project["root_path"])
    found = collect(base, root, project["id"], min(max(int((ctx or 16000) * 1.2), 6000), 60000))
    most = int(opt("sheet.files"))
    data = ask(ASK.format(most=most, found=found), _form(most))
    if not str(data.get("what") or "").strip():
        raise ValueError("The model gave an empty sheet. Try again.")
    data["important"] = [x for x in data.get("important") or [] if (root / str(x.get("path", "")).strip("/\\ ").replace("\\", "/")).exists() and x.get("path")][:most]
    test, tried = str(data.get("test") or "").strip(), ""
    if test and run and opt("sheet.try"):
        home = checks.find_tests(root / "x", root)
        places = [root / str(data.get("test_folder") or "").strip("/\\. ").replace("\\", "/"), root, *([home[0]] if home else [])]
        for place in dict.fromkeys(p.resolve() for p in places if p.is_dir()):
            worked, said = run(test, str(place))
            if worked:
                break
        data["test_folder"] = "" if place == root.resolve() else str(place)
        tried = "works" if worked else "tried, did not work: " + " ".join(str(said).split())[-300:]
        if worked:
            try:
                name = "test_" + (re.sub(r"[^a-z0-9]+", "_", project["name"].lower()).strip("_") or "project")[:30]
                toolbox.change(base, opt, {"op": "make", "name": name, "about": f"Runs the tests of {project['name']}.", "command": test, "why": "project sheet"},
                               project["id"], str(root), {"command": test, "cwd": data["test_folder"] or str(root)})
                data["recipe"] = name
            except ValueError:
                pass
    data["tried"] = tried
    return save(base, project["id"], root, data, _text(data, int(opt("sheet.words"))))


def _text(data: dict, words: int) -> str:
    lines = [f"What it is: {data.get('what', '')}"]
    for key, title in (("starts", "Where it starts"), ("run", "Start it"), ("test", "Run its tests")):
        if str(data.get(key) or "").strip():
            extra = f" ({data['tried']})" if key == "test" and data.get("tried") else " (not tried)" if key in ("run", "test") else ""
            extra += f" [in {data['test_folder']}]" if key == "test" and data.get("test_folder") else ""
            extra += f" [tool {data['recipe']}]" if key == "test" and data.get("recipe") else ""
            lines.append(f"{title}: {data[key]}{extra}")
    for key, title in (("careful", "Be careful"), ("parts", "Parts")):
        rows = [str(x).strip() for x in data.get(key) or [] if str(x).strip()]
        if rows:
            lines += [title + ":"] + ["- " + x for x in rows]
    if data.get("important"):
        lines += ["Important files:"] + [f"- {x['path']}: {x.get('why', '')}" for x in data["important"]]
    rows = [str(x).strip() for x in data.get("questions") or [] if str(x).strip()]
    if rows:
        lines += ["Not known yet:"] + ["- " + x for x in rows]
    return shorten("\n".join(lines), words)


def shorten(text: str, words: int) -> str:
    out, used = [], 0
    for line in text.splitlines():
        used += len(line.split())
        if used > words and out:
            out.append("(The rest was left out: the sheet is at its size limit.)")
            break
        out.append(line)
    return "\n".join(out)


def _stamp(root: Path, data: dict) -> dict:
    out = {}
    for x in data.get("important") or []:
        try:
            stat = (root / x["path"]).stat()
            out[x["path"]] = [stat.st_size, stat.st_mtime_ns]
        except OSError:
            continue
    return out


def save(base: Path, project_id: int, root: Path, data: dict, text: str, by_hand: bool = False) -> dict:
    open_db(base)
    now = db.now()
    with db.conn() as c:
        c.execute("INSERT INTO project_sheets (project_id, root, data, text, by_hand, files, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?) "
                  "ON CONFLICT(project_id) DO UPDATE SET root=excluded.root, data=excluded.data, text=excluded.text, by_hand=excluded.by_hand, "
                  "files=excluded.files, updated_at=excluded.updated_at",
                  (project_id, str(root), json.dumps(data, ensure_ascii=False), text, int(by_hand), json.dumps(_stamp(root, data)), now, now))
    from . import important
    important.forget()
    return get(base, project_id)


def stale(sheet: dict) -> str:
    """Why it should be looked at again, or ""."""
    root, old = Path(sheet["root"]), sheet["files"]
    if "test_folder" not in sheet["data"] and not sheet["by_hand"]:
        return "made by an older version of the app"
    gone = [p for p in old if not (root / p).exists()]
    if gone:
        return "no longer there: " + ", ".join(gone[:5])
    new = _stamp(root, sheet["data"])
    changed = [p for p in old if old[p] != new.get(p)]
    return f"{len(changed)} of its {len(old)} files changed since" if old and len(changed) * 2 > len(old) else ""


def old(sheet: dict) -> float:
    """Days since it was made."""
    try:
        import calendar
        return (time.time() - calendar.timegm(time.strptime(sheet["updated_at"], "%Y-%m-%dT%H:%M:%SZ"))) / 86400
    except (TypeError, ValueError):
        return 0.0


def note(base: Path, project_id, opt) -> str:
    """What goes to the model."""
    if not project_id or opt("sheet.make") == "off":
        return ""
    sheet = get(base, project_id)
    if not sheet or not sheet["text"].strip():
        return ""
    why = stale(sheet)
    return (f"\nProject sheet ({sheet['root']}" + (f"; may be out of date, {why}" if why else "") + "):\n" + shorten(sheet["text"], int(opt("sheet.words")))).rstrip()


def important(base: Path) -> dict[Path, str]:
    """For important.py: the files the sheets name."""
    open_db(base)
    with db.conn() as c:
        rows = c.execute("SELECT root, data FROM project_sheets").fetchall()
    return {Path(r["root"]) / x["path"]: str(x.get("why") or "named on the project sheet")[:200]
            for r in rows for x in json.loads(r["data"]).get("important") or [] if x.get("path")}


__all__ = ["cards", "get", "important", "make", "note", "save", "stale"]
