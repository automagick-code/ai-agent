"""The agent's tools: files inside ONE work folder, plus web search and page reading."""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from . import agent_web

LIMIT = 20_000          # most characters one tool may hand back to the model
GROUPS = ("read", "write", "web")
DEFAULT_GROUPS = ["read", "web"]


def _spec(name: str, about: str, required: str, **props: str) -> dict:
    return {"type": "function", "function": {"name": name, "description": about, "parameters": {
        "type": "object", "required": required.split(),
        "properties": {k: {"type": v} for k, v in props.items()}}}}


SPECS = {
    "read": [
        _spec("list_folder", "List files and folders. path '.' is the work folder.", "path", path="string"),
        _spec("read_file", "Read a text file. start_line begins at 1.", "path", path="string", start_line="integer"),
        _spec("search_files", "Find lines containing some text in the files of a folder.", "text", text="string", path="string"),
    ],
    "write": [
        _spec("write_file", "Create or replace a whole text file.", "path content", path="string", content="string"),
        _spec("edit_file", "Replace old_text with new_text. old_text must appear exactly once.",
              "path old_text new_text", path="string", old_text="string", new_text="string"),
    ],
    "web": [
        _spec("web_search", "Search the web. Returns titles, links and short descriptions.", "query", query="string"),
        _spec("web_fetch", "Read the text of a web page.", "url", url="string"),
    ],
}


def work_folder(app) -> Path:
    value = str(app.settings.load().get("work_folder") or "").strip()
    folder = Path(value) if value else Path.home() / "AgentWork"
    check_folder(app, folder)
    folder.mkdir(parents=True, exist_ok=True)
    return folder.resolve()


def check_folder(app, folder: Path) -> None:
    """The agent must never be able to change the app that runs it."""
    folder, base = folder.resolve(), app.base.resolve()
    if not folder.anchor or folder == Path(folder.anchor):
        raise ValueError("Pick a folder, not a whole drive.")
    if folder == base or folder in base.parents or base in folder.parents:
        raise ValueError("The work folder cannot contain, or be inside, the app's own folder.")


def enabled(app) -> list[str]:
    chosen = app.settings.load().get("agent_tools", DEFAULT_GROUPS)
    return [g for g in GROUPS if g in chosen]


def specs(groups: list[str]) -> list[dict]:
    return [s for g in groups for s in SPECS[g]]


def _inside(root: Path, path: str) -> Path:
    target = (root / (path or ".")).resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"Not allowed: {path} is outside the work folder.")
    return target


def _text(path: Path) -> str:
    if path.stat().st_size > 5_000_000:
        raise ValueError("That file is too big to read.")
    data = path.read_bytes()
    if b"\0" in data[:4096]:
        raise ValueError("That is not a text file.")
    return data.decode("utf-8", "replace")


def _save(root: Path, path: Path, content: str) -> str:
    if path.is_file():                      # keep the old version, so a bad edit can be undone
        keep = root / ".backup" / f"{time.time_ns()}-{path.name}"
        keep.parent.mkdir(exist_ok=True)
        shutil.copy2(path, keep)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8"))
    return f"Saved {path.relative_to(root).as_posix()} ({len(content)} characters)."


def _search(root: Path, folder: Path, text: str) -> str:
    found = []
    for path in sorted(folder.rglob("*")):
        if ".backup" in path.parts or ".git" in path.parts or not path.is_file() or root not in path.resolve().parents:
            continue
        try:
            lines = _text(path).splitlines()
        except (ValueError, OSError):
            continue
        for number, line in enumerate(lines, 1):
            if text.lower() in line.lower():
                found.append(f"{path.relative_to(root).as_posix()}:{number}: {line.strip()[:200]}")
        if len(found) >= 100:
            break
    return "\n".join(found[:100]) or "No matches."


def run(root: Path, name: str, args: dict, groups: list[str]) -> str:
    """Runs one tool call. Raises ValueError or OSError with a message the model can act on."""
    if name not in {s["function"]["name"] for s in specs(groups)}:
        raise ValueError(f"The tool {name} is not available.")
    try:
        if name == "web_search":
            return agent_web.search(str(args["query"]))[:LIMIT]
        if name == "web_fetch":
            return agent_web.fetch(str(args["url"]))[:LIMIT]
        if name == "search_files":
            return _search(root, _inside(root, str(args.get("path") or ".")), str(args["text"]))[:LIMIT]
        path = _inside(root, str(args["path"]))
        if name == "list_folder":
            return "\n".join(p.name + ("/" if p.is_dir() else "") for p in sorted(path.iterdir()))[:LIMIT] or "(empty)"
        if name == "read_file":
            lines = _text(path).splitlines(keepends=True)
            start = max(int(args.get("start_line") or 1), 1)
            body = "".join(lines[start - 1:])
            more = f"\n[cut off. The file has {len(lines)} lines; use start_line to read on]" if len(body) > LIMIT else ""
            return (body[:LIMIT] + more) or "(empty)"
        if name == "write_file":
            return _save(root, path, str(args["content"]))
        old, new, text = str(args["old_text"]), str(args["new_text"]), _text(path)
        if "\r\n" in text:
            old, new = old.replace("\r\n", "\n").replace("\n", "\r\n"), new.replace("\r\n", "\n").replace("\n", "\r\n")
        if not old or text.count(old) != 1:
            raise ValueError(f"old_text must appear exactly once; it appears {text.count(old) if old else 0} times.")
        return _save(root, path, text.replace(old, new))
    except KeyError as exc:
        raise ValueError(f"Missing argument: {exc.args[0]}") from exc
