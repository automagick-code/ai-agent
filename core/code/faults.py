"""Mistakes in a project that can be seen without running it: a name nobody made, an import of something that is not there, a call with too many or too few arguments. Python says so only when the line is reached, perhaps weeks later; the tests seldom reach it.
(Tried on this app itself, 12-27: three such lines had come into versions that passed all tests.) Only what is sure is named; where a name could come from somewhere this can not see, it says nothing."""
from __future__ import annotations

import ast
import builtins
import posixpath
import re
import symtable
import sys
import time
import warnings
from pathlib import Path

from . import index

GIVEN = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__path__", "__package__", "__spec__", "__loader__", "__builtins__", "__annotations__", "__class__", "__module__", "__qualname__", "__dict__", "__debug__", "__version__", "WindowsError", "reveal_type"}
MOST_FILES, SECONDS = 1500, 12
_kept: dict[str, tuple] = {}                          # path -> (stamp, what was read)


class _Py:
    """One Python file: what it has at its top level, what it uses."""

    def __init__(self, text: str) -> None:
        self.tree = ast.parse(text)
        self.attrs, self.calls, self.inside = [], [], set()      # a.b, calls, and the names of what stands inside of functions and classes
        self.open = "NameError" in text               # it looks for itself whether a name is there
        self.top, self.dynamic, self.imports, self.funcs, self.changed = set(), False, {}, {}, set()
        for node in ast.walk(self.tree):
            if isinstance(node, (ast.Name,)) and isinstance(node.ctx, (ast.Store, ast.Del)):
                self.changed.add(node.id)
            elif isinstance(node, ast.arg):
                self.changed.add(node.arg)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                self.changed.add(node.name)
            elif isinstance(node, ast.Global):
                self.top |= set(node.names)
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and isinstance(node.ctx, ast.Load):
                self.attrs.append((node.lineno, node.value.id, node.attr))
            elif isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute)) and isinstance(getattr(node.func, "value", node.func), ast.Name):
                self.calls.append(node)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self.inside |= {n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
        self._level(self.tree.body)
        table = symtable.symtable(text, "x", "exec")
        self.top |= {s.get_name() for s in table.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}
        self.asked = set(re.findall(r"(?:hasattr|getattr)\([^()]*?,\s*[\"'](\w+)[\"']", text))      # it looks whether these are there
        self.dynamic |= "__getattr__" in self.top or bool(re.search(r"\bglobals\(\)|\bexec\(|sys\.modules\[__name__\]|\bvars\(\)", text))
        self.missing = [] if self.dynamic or self.open else self._undefined(table)
        self.tree = None

    def _level(self, body: list, sure: bool = True) -> None:
        for node in body:
            if isinstance(node, ast.ImportFrom):
                for a in node.names:
                    if a.name == "*":
                        self.dynamic = True
                    else:
                        self.imports[a.asname or a.name] = ("." * node.level + (node.module or ""), a.name, node.lineno, sure)
            elif isinstance(node, ast.Import):
                for a in node.names:
                    if a.asname or "." not in a.name:
                        self.imports[a.asname or a.name] = (a.name, "", node.lineno, sure)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.funcs[node.name] = None if node.name in self.funcs or node.decorator_list or not sure else node
            elif isinstance(node, ast.ClassDef):
                self.funcs[node.name] = None
            else:                                     # if, try, with: it may be there or not
                for part in ("body", "orelse", "finalbody"):
                    if isinstance(inner := getattr(node, part, None), list):
                        self._level(inner, False)
                for h in getattr(node, "handlers", []):
                    self._level(h.body, False)

    def _undefined(self, table) -> list[tuple[int, str]]:
        want: set[str] = set()

        def go(t) -> None:
            for s in t.get_symbols():
                n = s.get_name()
                if s.is_referenced() and n not in self.top and n not in GIVEN and (s.is_global() and (s.is_declared_global() or not (s.is_assigned() or s.is_parameter() or s.is_imported() or s.is_namespace())) if str(t.get_type()).rsplit(".", 1)[-1].lower() != "module" else not s.is_assigned() and not s.is_imported() and not s.is_namespace()):
                    want.add(n)
            for c in t.get_children():
                if str(c.get_type()).rsplit(".", 1)[-1].lower() in ("function", "class", "module"):      # not the notes of types
                    go(c)
        go(table)
        if not want:
            return []
        notes = {id(x) for n in ast.walk(self.tree) for part in ("annotation", "returns") if (note := getattr(n, part, None)) is not None for x in ast.walk(note)}
        out: dict[str, int] = {}
        for n in ast.walk(self.tree):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in want and id(n) not in notes:
                out[n.id] = min(out.get(n.id, 10 ** 9), n.lineno)
        return [(line, name) for name, line in out.items()]


class _Js:
    def __init__(self, text: str) -> None:
        bare = re.sub(r"/\*.*?\*/", lambda m: "\n" * m[0].count("\n"), text, flags=re.S)
        bare = re.sub(r"(?m)^\s*//.*$", "", bare)
        self.out = set(re.findall(r"\bexport\s+(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?(?:function\*?|class|const|let|var|enum|type|interface|namespace)\s+([\w$]+)", bare))
        for part in re.findall(r"\bexport\s+(?:type\s+)?\{([^}]*)\}", bare):
            self.out |= {x.split(" as ")[-1].strip().removeprefix("type ").strip() for x in part.split(",")}
        self.dynamic = bool(re.search(r"\bexport\s+\*|\bmodule\.exports|\bexport\s+(?:const|let|var)\s+(?:[\{\[]|[\w$]+\s*=[^;\n]*,\s*[\w$]+\s*=)|\bexport\s*=", bare))
        self.default = bool(re.search(r"\bexport\s+default\b|\bas\s+default\b", bare))
        self.imports = [(bare[:m.start()].count("\n") + 1, m[1] or "", m[2]) for m in re.finditer(r"(?m)^\s*import\s+([\w$*\s{},]+?)\s+from\s*[\"']([^\"']+)[\"']", bare)]


def _read(path: Path, stamp: tuple):
    old = _kept.get(str(path))
    if old and old[0] == stamp:
        return old[1]
    text = path.read_bytes().decode("utf-8-sig", "replace").replace("\r\n", "\n")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            got = _Py(text) if path.suffix.lower() in index.PY else _Js(text)
    except (SyntaxError, ValueError, RecursionError):      # the check of the syntax says it
        got = None
    if len(_kept) > 4000:
        _kept.clear()
    _kept[str(path)] = (stamp, got)
    return got


def _module(here: str, dots: str, have: dict) -> str | None:
    """The file of this project that a Python import means; None = none of it, or not sure which."""
    level = len(dots) - len(dots.lstrip("."))
    if not level and dots.split(".")[0] in sys.stdlib_module_names:      # logging.py beside it is not what "import logging" gives
        return None
    path, folder = dots[level:].replace(".", "/"), posixpath.dirname(here)
    if level:
        for _ in range(level - 1):
            folder = posixpath.dirname(folder)
        full = posixpath.normpath(posixpath.join(folder, path)) if path else folder
        return next((t for t in (f"{full}.py", posixpath.join(full, "__init__.py")) if t in have), None)
    while True:                                       # from beside the file up to the top
        full = posixpath.join(folder, path) if folder else path
        found = [t for t in (f"{full}.py", f"{full}/__init__.py") if t in have]
        if found:
            return found[0]
        if not folder:
            return None
        folder = posixpath.dirname(folder)


def _has(target: str, name: str, have: dict) -> bool:
    mod = have[target]
    folder = posixpath.dirname(target)
    inner = target.endswith("__init__.py") and any(t in have for t in (posixpath.join(folder, f"{name}.py"), posixpath.join(folder, name, "__init__.py"))) or any(k.startswith(posixpath.join(folder, name) + "/") for k in have) and target.endswith("__init__.py")
    return mod is None or mod.dynamic or name in mod.top or name in GIVEN or bool(inner)


def _wrong_call(call: ast.Call, fn) -> str:
    a = fn.args
    if any(isinstance(x, ast.Starred) for x in call.args) or any(k.arg is None for k in call.keywords):
        return ""
    names = [x.arg for x in [*a.posonlyargs, *a.args]]
    if len(call.args) > len(names) and not a.vararg:
        return f"takes {len(names)} value{'s' if len(names) != 1 else ''}, {len(call.args)} are given"
    given = {k.arg for k in call.keywords}
    known = {*(x.arg for x in a.args), *(x.arg for x in a.kwonlyargs)}
    if not a.kwarg and (odd := sorted(given - known)):
        return f"has no argument {odd[0]!r}"
    need = names[:len(names) - len(a.defaults)][len(call.args):]
    left = [n for n in need if n not in given] + [x.arg for x, d in zip(a.kwonlyargs, a.kw_defaults) if d is None and x.arg not in given]
    return f"needs {', '.join(left)} too" if left else ""


def _python(name: str, mod: _Py, have: dict) -> list[tuple[int, str]]:
    out = [(line, f"the name {n!r} is not made anywhere") for line, n in mod.missing]
    own: dict[str, str] = {}                          # short name -> the project file it stands for
    funcs: dict[str, tuple] = {}
    for short, (dots, what, line, sure) in mod.imports.items():
        if not what:
            target = _module(name, dots, have)
        else:
            inner = _module(name, f"{dots}{what}" if dots.endswith(".") else f"{dots}.{what}", have)
            target = inner or _module(name, dots, have)
            if not inner and target:
                if not _has(target, what, have):
                    if sure:
                        out.append((line, f"{target} has no {what!r}"))
                elif have[target] and have[target].funcs.get(what) and short not in mod.changed:
                    funcs[short] = (have[target].funcs[what], target)
                continue
        if target and target != name and short not in mod.changed and not (not what and "." in dots and short == dots.split(".")[0]):
            own[short] = target
    for short, fn in mod.funcs.items():
        if fn is not None and short not in mod.changed and short not in mod.imports:
            funcs[short] = (fn, name)
    for line, short, attr in mod.attrs:
        if short in own and short not in mod.inside and attr not in mod.asked and not _has(own[short], attr, have):
            out.append((line, f"{own[short]} has no {attr!r}"))
    for n in mod.calls:
        fn = None
        if isinstance(n.func, ast.Name):
            fn, at = funcs.get(n.func.id, (None, "")) if n.func.id not in mod.inside else (None, "")
        elif n.func.value.id in own and n.func.value.id not in mod.inside and have[own[n.func.value.id]]:
            at = own[n.func.value.id]
            there = have[at]
            fn = there.funcs.get(n.func.attr) if n.func.attr not in there.changed else None
        if fn is not None and (why := _wrong_call(n, fn)):
            out.append((n.lineno, f"{fn.name} ({at}:{fn.lineno}) {why}"))
    return out


def _script(name: str, mod: _Js, have: dict, root: Path) -> list[tuple[int, str]]:
    out = []
    for line, names, src in mod.imports:
        if not src.startswith("."):
            continue
        full = posixpath.normpath(posixpath.join(posixpath.dirname(name), src.split("?")[0]))
        stem = re.sub(r"\.(?:js|mjs|jsx)$", "", full)
        target = next((t for t in (full, *(f"{b}{e}" for b in (full, stem) for e in (".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs", ".d.ts", "/index.js", "/index.ts", "/index.tsx", "/index.jsx"))) if t in have), None)
        if not target:
            if not (root / full).exists() and not any((root / f"{full}{e}").exists() for e in (".js", ".ts", ".tsx", ".jsx", ".json", ".vue", ".svelte", ".d.ts", "/index.js", "/index.ts")):
                out.append((line, f"there is no file {src!r}"))
            continue
        there = have[target]
        if there is None or there.dynamic:
            continue
        group = re.search(r"\{([^}]*)\}", names)
        for one in (group[1].split(",") if group else []):
            one = one.strip().removeprefix("type ").split(" as ")[0].strip()
            if one and one != "default" and one not in there.out:
                out.append((line, f"{target} does not export {one!r}"))
        first = re.match(r"\s*([\w$]+)\s*(?:,|$)", names)
        if first and not there.default:
            out.append((line, f"{target} has no default export"))
    return out


def look(root: Path) -> list[tuple[str, int, str]]:
    """[(file, line, what is wrong)] of a whole project, in order. [] also when the project is too large to look through."""
    root, have, began = Path(root).resolve(), {}, time.monotonic()
    for path, size, changed in index.files(root):
        if path.suffix.lower() in index.PY | index.JS:
            if len(have) >= MOST_FILES or time.monotonic() - began > SECONDS:
                return []
            try:
                have[path.relative_to(root).as_posix()] = _read(path, (size, changed))
            except OSError:
                continue
    out = []
    for name, mod in have.items():
        if mod is not None:
            for line, what in _python(name, mod, have) if isinstance(mod, _Py) else _script(name, mod, have, root):
                out.append((name, line, what))
    return sorted(x for x in set(out) if not _there(root, x[2]))


def _there(root: Path, what: str) -> bool:
    """A compiled part, or a file the project makes itself and does not list (.gitignore)."""
    m = re.fullmatch(r"(.+?) has no '(\w+)'", what)
    folder = (root / m[1]).parent if m else None
    return bool(m) and m[1].endswith("__init__.py") and folder.is_dir() and any(folder.glob(f"{m[2]}.*"))


def new(root: Path, before: list[tuple[str, int, str]]) -> list[str]:
    """What came in since then; the same mistake on another line is no new one."""
    old = {(f, w) for f, _n, w in before}
    return [f"{f}:{n}: {w}" for f, n, w in look(root) if (f, w) not in old]
