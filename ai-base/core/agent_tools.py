"""The agent's tools: files, delete, terminal, web. Descriptions are short to save context."""
from __future__ import annotations

from pathlib import Path

from . import agent_web, checks, clipboard, danger, dbview, recycle, shell, textfile
from .permissions import Access

LIMIT = 12_000          # most characters a web or list tool hands back (files: see textfile.py)


def _spec(action: str, tool: str, about: str, required: str, /, **props: str) -> tuple:
    return action, {"type": "function", "function": {"name": tool, "description": about, "parameters": {
        "type": "object", "required": required.split(),
        "properties": {k: {"type": v} for k, v in props.items()}}}}


SPECS = [
    _spec("read", "list_folder", "List a folder.", "path", path="string"),
    _spec("read", "read_file", "Read a text file, with line numbers. start_line and end_line: only that part.", "path",
          path="string", start_line="integer", end_line="integer"),
    _spec("read", "search_files", "Find where something is written: gives file, line number and line. Use this first, not "
          "findstr or a script. text: the exact text, or a pattern such as save|load. path: a file or folder. files: only "
          "these, e.g. *.py,*.js. around: lines to show before and after each match (0-10).", "text",
          text="string", path="string", files="string", around="integer"),
    _spec("read", "query_database", "Look inside a SQLite .db file (read only). Use this, not a script. Without sql: all "
          "tables and columns. With sql: one SELECT; every value comes with its column's real name.", "path",
          path="string", sql="string"),
    _spec("read", "code", "Understand a project's code without reading whole files. op: map (overview), find (where name is), "
          "show (one function's text), outline (path: what is in a file), callers (who uses name), trace (what name leads "
          "to, depth 1-6), impact (what may break if name changes, and its tests), live (RUN path, a Python script or test "
          "file, and list the functions that really ran; name: only under this function; test: one test; args: for the "
          "script). name: function, Class.method, file.py:function or a web address.",
          "op", op="string", name="string", path="string", depth="integer", test="string", args="string"),
    _spec("change", "write_file", "Create a text file, or replace a whole one. To change part of a file use edit_file.", "path content", path="string", content="string"),
    _spec("change", "edit_file", "Change part of a file: old_text (copied from the file, only one place) becomes new_text. "
          "Shows the result and checks the syntax.",
          "path old_text new_text", path="string", old_text="string", new_text="string"),
    _spec("delete", "delete", "Delete a file or folder (to Recycle Bin).", "path", path="string"),
    _spec("run", "run_command", "Run a Windows cmd command: programs, tests, git. Not for "
          "finding, reading or changing text or looking in a database: the other tools do that without quoting trouble. "
          "Python longer than one short line: write_file a .py file, then run it. cwd is optional.", "command", command="string", cwd="string"),
    _spec("run", "copy_to_clipboard", "Put text on the user's Windows clipboard.", "text", text="string"),
    _spec("run", "read_clipboard", "Read the text on the user's Windows clipboard.", ""),
    _spec("web", "web_search", "Search the web.", "query", query="string"),
    _spec("web", "web_fetch", "Read a web page.", "url", url="string"),
    _spec("plan", "memory", "Saved memory. op: search (text = words, or a number such as #32), add, update or drop (need id, the #number; "
          "update replaces the whole text, so look at it first; with keep it moves, e.g. to project or always). "
          "type: note, fact, decision, command, dependency, error, test, next, lesson, tool (give tool), "
          "preference, rule. keep: task, parent, goal (this job only: what you found or checked while doing it), project (would "
          "help in a DIFFERENT job on this project), always (every project). The date is kept by itself. keywords: tags. "
          "source: user, or file and lines; evidence: the words that show it. sure: high/medium/low. days: only "
          "if it is temporary. replaces: #id it makes out of date (with keep task = only for this task). clashes: "
          "#id it disagrees with when you cannot tell which is right. different: true = you saw the similar ones, save it too.",
          "op", op="string", id="integer", text="string", type="string", keep="string", keywords="string",
          tool="string", source="string", evidence="string", sure="string", days="integer", replaces="integer",
          clashes="integer", different="boolean"),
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


def _there(access: Access, path: Path) -> Path:
    if not path.exists():
        raise ValueError(textfile.missing(access, path))
    return path


def _save(path: Path, content: str) -> str:
    before = None
    if path.is_file():
        try:
            before = textfile.load(path)[0]
        except (ValueError, OSError):
            pass
    textfile.save(path, content)
    said = f"Saved {path} ({len(content)} characters, {len(textfile.rows(content))} lines"
    said += f"; it had {len(textfile.rows(before))} lines before)." if before is not None else ")."
    return said + checks.syntax(path, content, before)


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
            return textfile.search(access, _there(access, access.resolve(args.get("path") or ".")), str(args["text"]),
                                   args.get("files") or "", args.get("around") or 0)
        if name == "query_database":
            return dbview.look(_there(access, access.resolve(args["path"])), args.get("sql") or "")
        if name == "delete":
            path = access.writable(args["path"])
            _there(access, path)
            return f"{path} {recycle.recycle(path)}."
        path = access.writable(args["path"]) if ACTION.get(name) == "change" else access.resolve(args["path"])
        if name == "write_file":
            return _save(path, str(args["content"]))
        _there(access, path)
        if name == "list_folder":
            if path.is_file():
                raise ValueError(f"{path} is a file. Use read_file.")
            return "\n".join(p.name + ("/" if p.is_dir() else "") for p in sorted(path.iterdir()))[:LIMIT] or "(empty)"
        if path.is_dir():
            raise ValueError(f"{path} is a folder. Use list_folder.")
        if name == "read_file":
            return textfile.read(path, args.get("start_line"), args.get("end_line"))
        if name != "edit_file":
            raise ValueError(f"There is no tool called {name}.")
        before, made, encoding, said = textfile.edit(path, str(args["old_text"]), str(args["new_text"]))
        textfile.save(path, made, encoding)
        return f"Saved {path}.{said}" + checks.syntax(path, made, before)
    except KeyError as exc:
        raise ValueError(f"Missing argument: {exc.args[0]}") from exc
