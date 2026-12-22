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
from .code.live import python_for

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


def suites(root: Path) -> list[dict]:
    """The project's test collections and the command that runs each: worked out by the app, because the model guesses it wrong."""
    out = []
    try:
        parts = [root] + sorted(p for p in root.iterdir() if p.is_dir() and p.name not in _SKIP and not p.name.startswith((".", "_")))[:40]
    except OSError:
        return out
    for home in parts:
        start = next((home / n for n in ("tests", "test") if checks._has_tests(home / n)), None)
        if not start:
            continue
        top = home
        while (top / "__init__.py").is_file() and top != top.parent:
            top = top.parent
        python = python_for(home)
        try:                          # the shorter, relative way when Python belongs to the project
            python = os.path.relpath(python, top) if root in Path(python).parents else python
        except ValueError:
            pass
        python, where = f'"{python}"' if " " in python else python, start.relative_to(top).as_posix()
        files = sorted((p for p in start.glob("test*.py") if "windows" not in p.name), key=lambda p: p.stat().st_size)
        real = next((p for p in files if "def test" in _read(p, 20_000)), None)
        if not real:
            continue
        if checks._how(home, start) == "pytest":
            all_, one = f"{python} -m pytest -q {where}", f"{python} -m pytest -q {where}/{{file}}"
        else:
            if (start / "__init__.py").is_file():
                base = f"{python} -m unittest discover -s {where} -t ."
            else:                                 # 12-21: no package: the runner puts the folder on the path (portable Python)
                runner = str(Path(__file__).resolve().parent.parent / "tasks" / "unittest_here.py")
                base = f"{python} " + (f'"{runner}"' if " " in runner else runner) + f" discover -s {where}"
            all_, one = base, base + " -p {file}"
        out.append({"name": home.name if home != root else root.name, "folder": str(top), "all": all_, "one": one, "try": real.name})
    return out[:6]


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
    found = suites(root)
    if found:
        parts.append("Tests were found (the app adds the commands to the sheet itself): " + ", ".join(f"{x['name']} in {x['folder']}" for x in found))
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
careful: what in this project must not be touched or goes wrong easily. Nothing about your own tools, and no wishes or rules of the user: those are sent separately.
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
    data["tests"] = []
    for x in suites(root):
        worked, said = run(x["one"].replace("{file}", x["try"]), x["folder"]) if run and opt("sheet.try") else (None, "")
        data["tests"].append(dict(x, works=worked, said="" if worked or worked is None else " ".join(str(said).split())[:200]))
        if worked:
            try:
                name = "tests_" + (re.sub(r"[^a-z0-9]+", "_", x["name"].lower()).strip("_") or "project")[:30]
                if not any(r["name"] == name and r["card"].get("command") == x["one"] for r in cards.find(name, project["id"])):
                    toolbox.change(base, opt, {"op": "make", "name": name, "about": f"Runs the tests of {x['name']}: one file, or all.", "command": x["one"], "why": "project sheet",
                                               "inputs": {"file": f"test*.py for all of them, or one file such as {x['try']}"}}, project["id"], str(root), {"cwd": x["folder"]})
                data["tests"][-1]["recipe"] = name
            except ValueError:
                pass
    if data["tests"]:
        data["test"] = ""
    elif str(data.get("test") or "").strip() and run and opt("sheet.try"):              # tests the app does not know (not Python)
        place = (root / str(data.get("test_folder") or "").strip("/\\. ").replace("\\", "/")).resolve()
        worked, said = run(data["test"], str(place if place.is_dir() else root))
        data["tried"] = "works" if worked else "tried, did not work: " + " ".join(str(said).split())[-200:]
    return save(base, project["id"], root, data, _text(data, int(opt("sheet.words"))))


def _text(data: dict, words: int) -> str:
    lines = [f"What it is: {data.get('what', '')}"]
    for key, title in (("starts", "Where it starts"), ("run", "Start it"), ("test", "Run its tests")):
        if str(data.get(key) or "").strip():
            extra = f" ({data.get('tried') or 'not tried'})" if key == "test" else " (not tried)" if key == "run" else ""
            extra += f" [in {data['test_folder']}]" if key == "test" and data.get("test_folder") else ""
            lines.append(f"{title}: {data[key]}{extra}")
    for x in data.get("tests") or []:
        state = "works" if x.get("works") else "not tried" if x.get("works") is None else f"did not work: {x.get('said', '')}"
        lines.append(f"Tests of {x['name']}: in {x['folder']} run {x['all']} ({state}); one file: {x['one']}" + (f"; or your own tool {x['recipe']} with file" if x.get("recipe") else ""))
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
    if "tests" not in sheet["data"] and not sheet["by_hand"]:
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
