"""Who calls what. Each link is sure (followed through imports and classes) or a guess (only the name fits)."""
from __future__ import annotations

import posixpath
from collections import defaultdict

# method names so common that a matching name proves nothing
COMMON = set(dir(str)) | set(dir(list)) | set(dir(dict)) | set(dir(set)) | set(dir(bytes)) | {
    "read", "write", "close", "open", "run", "start", "stop", "load", "save", "send", "wait", "put", "execute", "commit",
    "exists", "resolve", "mkdir", "unlink", "read_text", "write_text", "strip", "match", "search", "group", "map",
    "filter", "forEach", "push", "then", "catch", "find", "some", "every", "slice", "add", "remove", "focus", "click"}


class Graph:
    """files: name -> what parse_py / parse_js found. ids are "file::function" ("file::" = the file's own top level)."""

    def __init__(self, root, files: dict) -> None:
        self.root, self.files = root, files
        self.defs: dict[str, dict] = {}
        self.by_name: dict[str, list[str]] = defaultdict(list)
        self.modules: dict[str, list[str]] = defaultdict(list)
        for name, data in files.items():
            for d in data["defs"]:
                key = f"{name}::{d['q']}"
                if key not in self.defs:
                    self.defs[key] = dict(d, file=name, id=key)
                    self.by_name[d["name"]].append(key)
            stem = name.rsplit(".", 1)[0]
            stem = stem[:-9] if stem.endswith("/__init__") else stem
            self.modules[stem.rsplit("/", 1)[-1]].append(name)
        self.routes: dict[str, list[str]] = defaultdict(list)     # web address -> the functions that answer it
        self.out: dict[str, list[dict]] = defaultdict(list)       # id -> what it leads to, in order
        self.into: dict[str, list[dict]] = defaultdict(list)      # id -> who leads to it
        self._link()

    # --- finding what a name means ---
    def _module(self, name: str, dots: str) -> str | None:
        """The project file an import means."""
        here = posixpath.dirname(name)
        if self.files[name]["lang"] == "js":
            if not dots.startswith((".", "/")):
                return None
            path = posixpath.normpath(posixpath.join(here, dots)) if dots[0] == "." else dots.lstrip("/")
            tries = [path] + [path + e for e in (".js", ".ts", ".tsx", ".jsx", ".mjs", "/index.js", "/index.ts")]
            return next((t for t in tries if t in self.files), None)
        level = len(dots) - len(dots.lstrip("."))
        path = dots[level:].replace(".", "/")
        if level:
            for _ in range(level - 1):
                here = posixpath.dirname(here)
            full = posixpath.normpath(posixpath.join(here, path)) if path else here
            return next((t for t in (full + ".py", posixpath.join(full, "__init__.py")) if t in self.files), None)
        fits = [f for f in self.modules.get(path.rsplit("/", 1)[-1], ())
                if f"/{f}".endswith((f"/{path}.py", f"/{path}/__init__.py"))]
        return max(fits, key=lambda f: (len(posixpath.commonpath([f, name])) if f[0] == name[0] else 0, -len(f)), default=None)

    def _imported(self, file: str, alias: str, depth: int = 0):
        """("file", name) or ("def", id) or None."""
        dots, what = self.files[file]["imports"][alias]
        if self.files[file]["lang"] == "py" and what:
            inner = self._module(file, f"{dots}{what}" if dots.endswith(".") else f"{dots}.{what}")
            if inner:
                return "file", inner
        target = self._module(file, dots)
        if not target or not what:
            return ("file", target) if target else None
        if f"{target}::{what}" in self.defs:
            return "def", f"{target}::{what}"
        if what in self.files[target]["imports"] and depth < 4:          # passed along by another file
            return self._imported(target, what, depth + 1)
        return None

    def _method(self, cls: str, name: str, depth: int = 0) -> str | None:
        if f"{cls}.{name}" in self.defs:
            return f"{cls}.{name}"
        d = self.defs.get(cls)
        for base in (d.get("bases") or []) if d and depth < 5 else []:
            for key, sure in self.resolve(d["file"], "", base, guess=False):
                found = self._method(key, name, depth + 1) if sure else None
                if found:
                    return found
        return None

    def _class_of(self, file: str, scope: str, made: str, depth: int) -> str | None:
        """The class of a value made by "Foo()" or noted as "Foo"; follows a function's "-> Foo" note."""
        if depth > 4 or not made:
            return None
        key = next((k for k, sure in self.resolve(file, scope, made.removesuffix("()"), False, depth + 1) if sure), None)
        if key and self.defs[key]["kind"] != "class":
            d = self.defs[key]
            return self._class_of(d["file"], "", d.get("returns") or "", depth + 1)
        return key

    def _first(self, file: str, scope: str, head: str, depth: int):
        """What the first word of a.b.c is: ("def"|"file"|"class"|"param"|"unknown", value) or None."""
        data, at = self.files[file], scope
        called, head = head.endswith("()"), head.removesuffix("()")
        while at and not called:
            d = self.defs.get(f"{file}::{at}")
            if d and d["kind"] == "function":
                if f"{file}::{at}.{head}" in self.defs:
                    return "def", f"{file}::{at}.{head}"
                typed = self._class_of(file, at, data["types"].get(at, {}).get(head, ""), depth)
                if typed:
                    return "class", typed
                if head in d["params"]:
                    return "param", (f"{file}::{at}", head)
                if head in d["locals"]:
                    return "unknown", None
            at = at.rpartition(".")[0]
        if called:
            made = self._class_of(file, scope, head, depth)
            return ("class", made) if made else ("unknown", None)
        if f"{file}::{head}" in self.defs:
            return "def", f"{file}::{head}"
        typed = self._class_of(file, "", data["types"].get("", {}).get(head, ""), depth)
        if typed:
            return "class", typed
        if head in data["imports"]:
            return self._imported(file, head) or ("outside", None)
        return None

    def resolve(self, file: str, scope: str, expr: str, guess: bool = True, depth: int = 0) -> list[tuple[str, bool]]:
        """[(id, sure)] for a name as written inside *scope*."""
        parts, now = expr.split("."), None
        if parts[0] in ("self", "cls", "this") and len(parts) > 1:
            at = scope
            while at and self.defs.get(f"{file}::{at}", {}).get("kind") != "class":
                at = at.rpartition(".")[0]
            now = ("class", f"{file}::{at}") if at else ("unknown", None)
            typed = self.files[file]["types"].get(at, {}).get(f"self.{parts[1]}", "")
            if typed and len(parts) > 2:
                made = self._class_of(file, at, typed, depth)
                now, parts = (("class", made) if made else ("unknown", None)), parts[1:]
            elif len(parts) > 2:
                now = ("unknown", None)
        elif "." not in expr or parts[0]:
            now = self._first(file, scope, parts[0], depth)
        if now and now[0] == "param" and len(parts) == 1:
            return []
        for part in parts[1:]:
            if not now or now[0] not in ("file", "class", "def"):
                break
            part = part.removesuffix("()")
            if now[0] == "file":
                key = f"{now[1]}::{part}"
                again = self._imported(now[1], part) if part in self.files[now[1]]["imports"] else None
                now = ("def", key) if key in self.defs else again or ("outside", None)
            else:
                key = self._method(now[1], part) if self.defs[now[1]]["kind"] == "class" else None
                now = ("def", key) if key else ("unknown", None)
        if now and now[0] == "def":
            return [(now[1], True)]
        last = parts[-1].removesuffix("()")
        if not guess or len(parts) < 2 or (now and now[0] in ("outside", "file")) or last in COMMON:
            return []
        lang = self.files[file]["lang"]
        fits = [k for k in self.by_name.get(last, ()) if self.files[self.defs[k]["file"]]["lang"] == lang
                and self.defs[k]["in_class"]]
        return [(k, False) for k in fits] if 0 < len(fits) <= 3 else []

    # --- building the links ---
    def _add(self, source: str, target: str, line: int, how: str, sure: bool) -> None:
        link = {"from": source, "to": target, "line": line, "how": how, "sure": sure}
        if not any(x["to"] == target and x["line"] == line for x in self.out[source]):
            self.out[source].append(link)
            self.into[target].append(link)

    def _link(self) -> None:
        for name, data in self.files.items():
            for path, expr, _line in data["routes"]:
                key = f"{name}::{expr}" if f"{name}::{expr}" in self.defs else next(
                    (k for k, sure in self.resolve(name, "", expr, False) if sure), None)
                if key and key not in self.routes[path]:
                    self.routes[path].append(key)
        handed, waiting = defaultdict(set), []       # functions given to a parameter; parameters that are called
        for name, data in self.files.items():
            for scope, how, expr, line, passed in data["uses"]:
                source = f"{name}::{scope}"
                found = self.resolve(name, scope, expr, guess=how == "call")
                for key, sure in found:
                    if key != source or how == "call":
                        self._add(source, key, line, how, sure)
                if how != "call":
                    continue
                for slot, value in passed if len(found) == 1 else ():
                    target = self.defs[found[0][0]]
                    target = self.defs.get(f"{found[0][0]}.__init__", target) if target["kind"] == "class" else target
                    if isinstance(slot, int):
                        slot += target["in_class"] and target["params"][:1] == ["self"]
                        slot = target["params"][slot] if slot < len(target["params"]) else ""
                    for key, sure in self.resolve(name, scope, value, False):
                        if sure and slot:
                            handed[(target["id"], slot)].add(key)
                if not found and "." not in expr:
                    first = self._first(name, scope, expr, 0)
                    if first and first[0] == "param":
                        waiting.append((source, first[1], line))
            for path, scope, line in data["urls"]:
                for key in self.routes.get(path, ()):
                    self._add(f"{name}::{scope}", key, line, "web", len(self.routes[path]) == 1)
        for source, slot, line in waiting:
            for key in sorted(handed.get(slot, ()))[:4]:
                self._add(source, key, line, "handed in", False)
            if not handed.get(slot):
                self.out[source].append({"from": source, "to": "", "line": line, "how": "unknown", "sure": False,
                                         "name": slot[1]})
        for links in self.out.values():
            links.sort(key=lambda x: x["line"])
