"""The index of one project's code. Only changed files are read again. Saved in config/maps, never in the project."""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

from . import parse_js, parse_py
from .links import Graph
from .. import home

VERSION = 2
PY, JS = {".py", ".pyw"}, {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"}
OTHER = {".html", ".css", ".c", ".cpp", ".h", ".hpp", ".cs", ".java", ".go", ".rs", ".bat", ".ps1", ".vbs", ".php",
         ".rb", ".kt", ".swift", ".lua", ".sh"}
CODE = PY | JS | OTHER
SKIP = {"__pycache__", "node_modules", "site-packages", "venv", "env", "dist", "build", "python3152", "Models",
        "runtime", "_old", "_ready", "archive"}
MAX_FILES, MAX_BYTES, MAX_SECONDS = 4000, 500_000, 20
_NAMES = re.compile(r"^\s*(?:[\w<>\[\]]+\s+)*?(?:class|struct|interface|func|fn|function|def|sub)\s+([A-Za-z_]\w*)", re.I)
_open: dict[str, tuple] = {}         # folder -> (what the files looked like, Graph)
_lock = threading.RLock()


def _ignored(root: Path) -> list[str]:
    """Folders and files the project's .gitignore leaves out (the plain lines; no "!" rules)."""
    try:
        lines = (root / ".gitignore").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [x.strip().strip("/") for x in lines if x.strip() and x.strip()[0] not in "#!" and x.strip().strip("/*")]


def files(root: Path):
    """(path, size, changed) of every code file. Stops early in a huge folder."""
    ignored, count, started = _ignored(root), 0, time.monotonic()
    for folder, inner, names in os.walk(root):
        near = Path(folder).relative_to(root).as_posix()

        def out(name: str) -> bool:
            path = name if near == "." else f"{near}/{name}"
            return any(fnmatch.fnmatch(path if "/" in rule else name, rule) for rule in ignored)

        inner[:] = sorted(d for d in inner if d not in SKIP and not d.startswith(".") and not out(d))
        for name in sorted(names):
            if Path(name).suffix.lower() not in CODE or name.endswith(".min.js") or out(name):
                continue
            path = Path(folder) / name
            try:
                stat = path.stat()
            except OSError:
                continue
            if stat.st_size <= MAX_BYTES and not path.is_symlink():
                count += 1
                yield path, stat.st_size, stat.st_mtime_ns
        if count >= MAX_FILES or time.monotonic() - started > MAX_SECONDS:
            return


def _plain(text: str) -> dict:
    """Other languages: names and lines only."""
    defs = []
    for n, line in enumerate(text.splitlines(), 1):
        m = _NAMES.match(line)
        if m:
            defs.append({"q": m[1], "name": m[1], "kind": "function", "line": n, "end": n, "args": "", "doc": "",
                         "params": [], "locals": [], "in_class": False})
    for a, b in zip(defs, defs[1:]):
        a["end"] = max(a["line"], b["line"] - 1)
    if defs:
        defs[-1]["end"] = max(defs[-1]["line"], len(text.splitlines()))
    return {"lang": "other", "doc": "", "defs": defs, "uses": [], "imports": {}, "types": {}, "routes": [], "urls": [],
            "gets": {}, "words": []}


def read(path: Path, old: dict | None = None) -> dict:
    text = path.read_bytes().decode("utf-8-sig", "replace").replace("\r\n", "\n")
    kind = path.suffix.lower()
    try:
        made = parse_py.parse(text) if kind in PY else parse_js.parse(text) if kind in JS else _plain(text)
    except (SyntaxError, ValueError, RecursionError) as exc:      # half-edited: keep what was known, and say so
        made = dict(old or _plain(text), error=f"does not parse: {exc}"[:160])
    return dict(made, lines=len(text.splitlines()))


def _store(base: Path, root: Path) -> Path:
    return home.kept(base) / "maps" / f"index-{hashlib.sha1(str(root).lower().encode()).hexdigest()[:12]}.json"


def load(base: Path, root: Path) -> Graph:
    """The project's code as it is on disk now."""
    root = root.resolve()
    with _lock:
        found = list(files(root))
        look = tuple((str(p), s, t) for p, s, t in found)
        known = _open.get(str(root))
        if known and known[0] == look:
            return known[1]
        store = _store(base, root)
        try:
            saved = json.loads(store.read_text(encoding="utf-8"))
            saved = saved["files"] if saved.get("version") == VERSION else {}
        except (OSError, ValueError, KeyError, AttributeError):
            saved = {}
        now = {}
        for path, size, changed in found:
            name = path.relative_to(root).as_posix()
            old = saved.get(name)
            if old and old.get("stamp") == [size, changed]:
                now[name] = old
                continue
            try:
                now[name] = dict(read(path, old), stamp=[size, changed])
            except OSError:
                continue
        if now != saved:
            try:
                store.parent.mkdir(parents=True, exist_ok=True)
                temp = store.with_suffix(".tmp")
                temp.write_text(json.dumps({"version": VERSION, "root": str(root), "files": now}), encoding="utf-8")
                os.replace(temp, store)
            except OSError:              # only slower next time
                pass
        graph = Graph(root, now)
        _open.clear()                    # one project in memory at a time
        _open[str(root)] = (look, graph)
        return graph
