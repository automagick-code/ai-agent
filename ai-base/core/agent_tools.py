"""The agent's tools: files, delete, terminal, web. Descriptions are short to save context."""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from . import agent_web, clipboard, danger, recycle, shell
from .permissions import Access

LIMIT = 12_000          # most characters a file or web tool hands back
SKIP = {".git", ".backup", ".trash", "__pycache__", "node_modules", "python3152", "Models", "runtime", "_old", "_ready"}


def _spec(action: str, tool: str, about: str, required: str, /, **props: str) -> tuple:
    return action, {"type": "function", "function": {"name": tool, "description": about, "parameters": {
        "type": "object", "required": required.split(),
        "properties": {k: {"type": v} for k, v in props.items()}}}}


SPECS = [
    _spec("read", "list_folder", "List a folder.", "path", path="string"),
    _spec("read", "read_file", "Read a text file from start_line.", "path", path="string", start_line="integer"),
    _spec("read", "search_files", "Find lines containing text, in a file or folder.", "text", text="string", path="string"),
    _spec("read", "code", "Understand a project's code without reading whole files. op: map (overview), find (where name is), "
          "show (one function's text), outline (path: what is in a file), callers (who uses name), trace (what name leads "
          "to, depth 1-6), impact (what may break if name changes, and its tests), live (RUN path, a Python script or test "
          "file, and list the functions that really ran; name: only under this function; test: one test; args: for the "
          "script). name: function, Class.method, file.py:function or a web address.",
          "op", op="string", name="string", path="string", depth="integer", test="string", args="string"),
    _spec("change", "write_file", "Create or replace a text file.", "path content", path="string", content="string"),
    _spec("change", "edit_file", "Replace old_text (must occur once) with new_text.",
          "path old_text new_text", path="string", old_text="string", new_text="string"),
    _spec("delete", "delete", "Delete a file or folder (to Recycle Bin).", "path", path="string"),
    _spec("run", "run_command", "Run a Windows cmd command. cwd is optional.", "command", command="string", cwd="string"),
    _spec("run", "copy_to_clipboard", "Put text on the user's Windows clipboard.", "text", text="string"),
    _spec("run", "read_clipboard", "Read the text on the user's Windows clipboard.", ""),
    _spec("web", "web_search", "Search the web.", "query", query="string"),
    _spec("web", "web_fetch", "Read a web page.", "url", url="string"),
    _spec("plan", "memory", "Saved memory. op: search (text = words), add, update or drop (need id, the #number; update with keep "
          "moves it, e.g. to project or always). "
          "type: note, fact, decision, command, dependency, error, test, next, lesson, tool (give tool), "
          "preference, rule. keep: task, parent, goal, project (this one), always (every project). keywords: tags. "
          "source: user, or file and lines; evidence: the words that show it. sure: high/medium/low. days: only "
          "if it is temporary. replaces: #id it makes out of date (with keep task = only for this task). clashes: "
          "#id it disagrees with when you cannot tell which is right.",
          "op", op="string", id="integer", text="string", type="string", keep="string", keywords="string",
          tool="string", source="string", evidence="string", sure="string", days="integer", replaces="integer",
          clashes="integer"),
    _spec("plan", "ask_for_help", "Ask the user's helper model for help when stuck. Fill every field.", "step done happened tried code", step="string", done="string", happened="string", tried="string", code="string"),
]
ACTION = {s["function"]["name"]: a for a, s in SPECS}


def specs(modes: dict) -> list[dict]:
    tools = [s for a, s in SPECS if modes.get(a) != "off"]
    return tools if len(tools) > 1 else []          # the plan alone is not worth it


def gate(access: Access, name: str, args: dict) -> dict | None:
    """None = go ahead. A dict = ask the user first. ValueError = not allowed."""
    if name in ("memory", "remember", "ask_for_help"):
        return None
    action = ACTION.get(name)
    if name == "code" and args.get("op") == "live" and action:       # it runs a program: same rules as a command
        return gate(access, "run_command", {"command": f'python "{args.get("path") or ""}" {args.get("args") or ""}'.strip()})
    if not action or access.modes[action] == "off":
        raise ValueError(f"The tool {name} is not available.")
    ask = access.modes[action] == "ask"
    try:
        if name == "run_command":
            command, cwd = str(args["command"]), access.resolve(args.get("cwd") or ".")
            deletes, warnings, lines = danger.inspect(command, cwd)
            if deletes and access.modes["delete"] == "off":
                raise ValueError("Deleting is switched off, and this command deletes.")
            if not (ask or warnings or (deletes and access.modes["delete"] == "ask")):
                return None
            what = "Runs a command that DELETES files" if deletes else "Runs a command"
            summary = ("WARNING: " + "; ".join(warnings) + ". " if warnings else "") + f"{what} in {cwd}"
            return {"summary": summary, "detail": "\n".join(lines) or command[:800]}
        if action in ("change", "delete"):
            path = access.writable(args["path"])
            if action == "delete" and (path == Path(path.anchor) or path in access.roots or path == Path.home()):
                raise ValueError("A whole drive, your user folder or an allowed folder itself cannot be deleted.")
            system = bool(danger.SYSTEM.search(str(path)))
            if not (ask or system):
                return None
            count = sum(1 for p in path.rglob("*") if p.is_file()) if action == "delete" and path.is_dir() else 1
            verb = f"DELETES {count} file(s)" if action == "delete" else "Changes a file"
            return {"summary": ("WARNING: Windows system folder. " if system else "") + verb, "detail": str(path)}
    except KeyError as exc:
        raise ValueError(f"Missing argument: {exc.args[0]}") from exc
    return {"summary": f"Wants to use {name}", "detail": str(args)[:800]} if ask else None


def _text(path: Path) -> str:
    if path.stat().st_size > 5_000_000:
        raise ValueError("That file is too big to read.")
    data = path.read_bytes()
    if b"\0" in data[:4096]:
        raise ValueError("That is not a text file.")
    return data.decode("utf-8", "replace")


def _save(access: Access, path: Path, content: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8"))
    return f"Saved {path} ({len(content)} characters)."


def _files(folder: Path):
    if folder.is_file():
        yield folder
        return
    for child in sorted(folder.iterdir()):
        if child.is_symlink() or child.name in SKIP:
            continue
        try:
            yield from _files(child)
        except OSError:
            continue


def _search(folder: Path, text: str) -> str:
    found, started = [], time.monotonic()
    for path in _files(folder):
        try:
            lines = _text(path).splitlines()
        except (ValueError, OSError):
            continue
        found += [f"{path}:{n}: {line.strip()[:200]}" for n, line in enumerate(lines, 1) if text.lower() in line.lower()]
        if len(found) >= 60 or time.monotonic() - started > 30:
            break
    return "\n".join(found[:60]) or "No matches."


def run(access: Access, name: str, args: dict) -> str:
    """Runs one tool call. Raises ValueError or OSError with a message the model can act on."""
    try:
        if name == "ask_for_help":
            from .help_request import build
            text = build(str(args["step"]), str(args["done"]), str(args["happened"]),
                         str(args["tried"]), str(args["code"]))
            return "HELP REQUEST - show this, then stop:\n\n```text\n" + text + "\n```"
        if name == "copy_to_clipboard":
            return clipboard.copy(str(args["text"]))
        if name == "read_clipboard":
            return clipboard.paste()[:LIMIT] or "(clipboard is empty)"
        if name == "web_search":
            return agent_web.search(str(args["query"]))[:LIMIT]
        if name == "web_fetch":
            return agent_web.fetch(str(args["url"]))[:LIMIT]
        if name == "run_command":
            return shell.run(str(args["command"]), access.resolve(args.get("cwd") or "."))
        if name == "search_files":
            return _search(access.resolve(args.get("path") or "."), str(args["text"]))[:LIMIT]
        if name == "delete":
            path = access.writable(args["path"])
            if not path.exists():
                raise ValueError(f"{path} does not exist.")
            return f"{path} {recycle.recycle(path)}."
        path = access.writable(args["path"]) if ACTION.get(name) == "change" else access.resolve(args["path"])
        if name == "list_folder":
            return "\n".join(p.name + ("/" if p.is_dir() else "") for p in sorted(path.iterdir()))[:LIMIT] or "(empty)"
        if name == "read_file":
            lines = _text(path).splitlines(keepends=True)
            start = max(int(args.get("start_line") or 1), 1)
            body = "".join(lines[start - 1:])
            more = f"\n[cut off. {len(lines)} lines total; use start_line or search_files]" if len(body) > LIMIT else ""
            return (body[:LIMIT] + more) or "(empty)"
        if name == "write_file":
            return _save(access, path, str(args["content"]))
        old, new, text = str(args["old_text"]), str(args["new_text"]), _text(path)
        if "\r\n" in text:
            old, new = old.replace("\r\n", "\n").replace("\n", "\r\n"), new.replace("\r\n", "\n").replace("\n", "\r\n")
        if not old or text.count(old) != 1:
            raise ValueError(f"old_text must appear exactly once; it appears {text.count(old) if old else 0} times.")
        return _save(access, path, text.replace(old, new))
    except KeyError as exc:
        raise ValueError(f"Missing argument: {exc.args[0]}") from exc
