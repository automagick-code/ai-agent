"""The agent's `code` tool: which folder it is about, then the answer."""
from __future__ import annotations

from pathlib import Path

from . import codemap, faults, flow, index, live, views

OPS = ("check", "map", "find", "show", "outline", "callers", "trace", "impact", "live")
SIGNS = (".git", "AGENTS.md", "pyproject.toml", "package.json", "setup.py", "requirements.txt", "Cargo.toml", "go.mod")


def _int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def root_for(access, project_folder, path=None) -> Path:
    """The project folder; else the folder around *path* that looks like a project; else where tools start."""
    home = access.resolve(project_folder) if project_folder else None
    if path:
        at = _path(access, home, path)
        if home and (at == home or home in at.parents):
            return home
        at = at if at.is_dir() else at.parent
        for folder in [at, *at.parents]:
            try:
                access.resolve(str(folder))
            except ValueError:
                break
            if folder in (Path.home(), Path(folder.anchor)):
                break
            if any((folder / s).exists() for s in SIGNS):
                return folder
        return _allowed(access, at)
    return home or access.resolve(".")


def _allowed(access, at: Path) -> Path:
    """No sign of a project: the allowed folder it is in, or the folder in there when that only holds projects."""
    top = next((r for r in access.roots if at == r or r in at.parents), None)
    if top is None or top in (at, Path.home(), Path(top.anchor)):
        return at
    if any(p.suffix.lower() in index.CODE for p in top.iterdir() if p.is_file()):
        return top
    return top / at.relative_to(top).parts[0]


def _path(access, home, path) -> Path:
    """Relative paths may start in the project folder or where the other tools start."""
    text = str(path).strip()
    if home and not Path(text).is_absolute() and (home / text).exists():
        return access.resolve(str(home / text))
    return access.resolve(text)


def live_args(access, args: dict, project_folder=None) -> dict:
    """The same request with the full path, so the safety check reads the very file that will run."""
    home = access.resolve(project_folder) if project_folder else None
    return dict(args, path=str(_path(access, home, args["path"]))) if args.get("path") else args


def _known(graph, path: str) -> bool:
    try:
        return bool(views.file_named(graph, path))
    except ValueError:
        return False


def run(base: Path, access, args: dict, project_folder=None) -> str:
    """A name that is not found is an answer, so the app does not treat the tool as broken."""
    try:
        return _run(base, access, args, project_folder)
    except views.Miss as miss:
        return str(miss)


def _run(base: Path, access, args: dict, project_folder=None) -> str:
    op, name, path = str(args.get("op") or "").strip().lower(), str(args.get("name") or "").strip(), args.get("path")
    if op not in OPS:
        raise ValueError("op must be one of: " + ", ".join(OPS))
    home = root_for(access, project_folder)
    if path and op != "live" and not _path(access, home, path).exists() and home.is_dir() and _known(index.load(base, home), path):
        root = home                              # a short name like agent_loop.py
    else:
        root = root_for(access, project_folder, path)
    if not root.is_dir():
        raise ValueError(f"{root} is not a folder. Give path.")
    if op == "live":
        if not path:
            raise ValueError("op live needs path: a script or a test file. name: show only what runs under that function. "
                             "test: run only this test. args: words for the script.")
        file = _path(access, home, path)
        calls, ended, said = live.run(root, file, args.get("args") or "", args.get("test") or "")
        return live.tell(calls, ended, said, name)
    if op == "check":
        rows = faults.look(root)
        return f"Looked through the code of {root.name} without running it: " + ("no name is missing, every import and call fits. (Python and JavaScript only; what a program does wrong, the tests show.)" if not rows else f"{len(rows)} mistakes that show only when the line is reached:\n" + "\n".join(f"- {f}:{n}: {w}" for f, n, w in rows[:40]) + (f"\n... and {len(rows) - 40} more" if len(rows) > 40 else ""))
    graph = index.load(base, root)
    if not graph.files:
        raise ValueError(f"No code files in {root}. Give path.")
    if op == "map":
        focus = [views.file_named(graph, path)] if path and Path(str(path)).suffix else []
        return codemap.make(graph, focus)
    if op == "outline":
        return views.outline(graph, path or name)
    if path and name and ":" not in name and not name.startswith("/") and _known(graph, path):
        name = f"{views.file_named(graph, path)}:{name}"
    if op == "trace":
        return flow.trace(graph, name, _int(args.get("depth"), 3))
    return {"find": views.find, "show": views.show, "callers": flow.callers, "impact": flow.impact}[op](graph, name)


def first_map(base: Path, access, args: dict, project_folder, messages: list) -> str:
    """The map, once, with the first look at code: it then stays in the history (and in the model's cache)."""
    if any(codemap.START in str(m.get("content", "")) for m in messages):
        return ""
    try:
        root = root_for(access, project_folder, args.get("path"))
        graph = index.load(base, root)
        if len(graph.files) < 3:
            return ""
        return "\n\n[app note] Added by the app, not part of the result above:\n" + codemap.make(graph)
    except (ValueError, OSError):
        return ""
