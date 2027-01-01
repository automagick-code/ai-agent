"""FILES AS LINKS IN THE CHAT (his word 01-01 14:18: "I would rather just be able to click on the file name and it opens that file"). A name or a path that stands in the chat: open it, show it in its folder, or its content right in the chat.
Opened with its own program are only documents, tables, texts and pictures. Anything that can run is never started by a click, only its folder opens."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from core import appdb, downloads, permissions, places, projects, sheet_look

PROGRAM = (*sheet_look.OPENS, ".ods", ".docx", ".odt", ".pdf", ".md", ".txt", ".log", ".json", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".pptx", ".mp4", ".mkv", ".webm", ".mp3", ".wav", ".srt", ".epub")
CODE = (".py", ".js", ".ts", ".html", ".htm", ".css", ".ps1", ".bat", ".cmd", ".sql", ".yaml", ".yml", ".toml", ".ini", ".xml", ".c", ".cpp", ".h", ".cs", ".java", ".go", ".rs", ".lua")      # shown as text in Notepad, never run
TEXT, LINES, LOOKED = 60_000, 400, 30_000


def find(app, name: str, chat: str) -> Path:
    """Where the chat works: the project's folder first, then the opened folders. A name alone is looked for inside, the newest one counts."""
    name = str(name or "").strip().strip("\"'`")
    if not name or len(name) > 1000 or "\x00" in name or "://" in name:
        raise ValueError("That is no file.")
    path = Path(name).expanduser()
    if path.is_absolute():
        if not path.exists():
            raise ValueError(f"{path} is not there any more.")
        return path
    appdb.open_db(app.base)
    access = permissions.Access(app, chat)
    here = (projects.get(projects._chats(app.base).get(chat)) or {}).get("root_path")
    roots = [Path(r) for r in dict.fromkeys([str(here)] if here else []) if Path(r).is_dir()] + [Path(r) for r in access.roots if Path(r).is_dir()]
    for root in roots:
        if (root / path).exists():
            return (root / path).resolve()
    best = None
    for root in roots[:1] if here else roots:
        for n, p in enumerate(root.rglob(path.name)):
            if n > 200:
                break
            if not p.is_file() or any(part in (".git", "node_modules", "__pycache__") for part in p.parts) or len(path.parts) > 1 and not p.as_posix().endswith(path.as_posix()):
                continue
            if best is None or p.stat().st_mtime > best.stat().st_mtime:
                best = p
    if not best:
        raise ValueError(f"{path.name} was not found in the folder of this chat.")
    return best.resolve()


def show(path: Path) -> dict:
    kind = path.suffix.lower()
    if kind in sheet_look.OPENS:
        return {"kind": "table", "path": str(path), **sheet_look.look(path)}
    if places.secret(str(path)):
        raise ValueError("Files with keys are not shown here.")
    if kind in (".md", ".txt", ".log", ".json", ".srt", *CODE):
        data = path.read_bytes()[:TEXT * 4]
        text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace")
        lines = text[:TEXT].splitlines()
        cut = len(lines) > LINES or len(text) > TEXT or path.stat().st_size > len(data)
        return {"kind": "md" if kind == ".md" else "text", "path": str(path), "text": "\n".join(lines[:LINES]), "more": cut}
    raise ValueError("This kind of file can not be shown here.")


def post(app, req):
    """{do: open, folder or show, path: a name or a whole path, chat}"""
    b = req["body"]
    path = find(app, b.get("path"), str(b.get("chat") or "")[:40])
    if b.get("do") == "show":
        return show(path)
    if os.name != "nt":
        raise ValueError("Only on Windows.")
    kind, strange = path.suffix.lower(), downloads.of(app.base, path)
    if b.get("do") == "open" and path.is_dir():
        os.startfile(str(path))
    elif b.get("do") == "open" and kind in PROGRAM and not (strange and not downloads.safe(path)):
        os.startfile(str(path))
    elif b.get("do") == "open" and kind in CODE and not strange:
        subprocess.Popen(["notepad.exe", str(path)])
    else:
        subprocess.Popen(["explorer", f"/select,{path}"])
        return {"ok": True, "folder": True}
    return {"ok": True}


def listing(app, req):
    """What was downloaded, the newest first (page Computer use, Browser)."""
    return {"rows": [{**r, "story": downloads.story(r)} for r in downloads.listing(app.base)[:200]]}


ROUTES = {("POST", "/api/files"): post, ("GET", "/api/downloads"): listing}
