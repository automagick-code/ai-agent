"""Who calls what. Each link is sure (followed through imports and classes) or a guess (only the name fits)."""
from __future__ import annotations

import posixpath
from collections import defaultdict

from .names import is_test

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
        self.handed: dict[tuple, dict] = defaultdict(dict)        # (function, argument) -> {what is put in: from where}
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
                and self.defs[k]["in_class"] and (is_test(file) or not is_test(self.defs[k]["file"]))]
        return [(k, False) for k in fits] if 0 < len(fits) <= 3 else []

    # --- functions kept in variables and arguments ---
    @staticmethod
    def real(keys) -> list[str]:
        """Without what only tests put in, unless nothing else does."""
        keys = sorted(keys)
        return [k for k in keys if not is_test(k.split("::")[0])] or keys

    def values(self, file: str, scope: str, expr: str, line: int = 10 ** 9, depth: int = 0) -> list[str]:
        """The project functions this name may stand for at this line."""
        if depth > 5:
            return []
        found = [k for k, sure in self.resolve(file, scope, expr, False) if sure and self.defs[k]["kind"] != "class"]
        at, gets = scope, self.files[file]["gets"]
        while True:
            for source, place, set_at in gets.get(at, {}).get(expr, ()):
                if at == scope and set_at >= line:
                    continue
                if source == "<lambda>":
                    found.append(f"{file}::{at}")
                elif source.endswith("()"):
                    for key, sure in self.resolve(file, at, source[:-2], False):
                        found += self._given_back(key, place, depth) if sure else []
                elif source != expr:
                    found += self.values(file, at, source, set_at, depth + 1)
            found += self.handed.get((f"{file}::{at}", expr), ())
            if not at:
                break
            at = at.rpartition(".")[0]
        return [k for k in dict.fromkeys(found) if k in self.defs]

    def _given_back(self, key: str, place, depth: int) -> list[str]:
        """The functions a function returns (place: which one of a group)."""
        d, found = self.defs[key], []
        for what in d.get("gives") or []:
            what = what if not isinstance(what, list) else what[place] if place is not None and place < len(what) else ""
            if what == "<lambda>":
                found.append(key)
            elif what and "(" not in what:
                found += self.values(d["file"], d["q"], what, depth=depth + 1)
        return found

    # --- building the links ---
    def _add(self, source: str, target: str, line: int, how: str, sure: bool) -> None:
        link = {"from": source, "to": target, "line": line, "how": how, "sure": sure}
        if not any(x["to"] == target and x["line"] == line for x in self.out[source]):
            self.out[source].append(link)
            self.into[target].append(link)

    def _by_name(self, file: str, calls) -> None:
        """C, C#, Java, Lua and so on (parse_other.py): who calls whom by the name. Sure when only one has it, or when the class is said."""
        for line, scope, expr in calls:
            of, _, last = expr.rpartition(".")
            fits = [k for k in self.by_name.get(last, ()) if self.files[self.defs[k]["file"]]["lang"] == "other"]
            if not fits:
                continue
            mine = scope.rpartition(".")[0]
            best = ([k for k in fits if of and f".{self.defs[k]['q']}".endswith(f".{of}.{last}")] or ([k for k in fits if self.defs[k]["file"] == file and self.defs[k]["q"] == f"{mine}.{last}".lstrip(".")] if not of or of in ("this", "self") else [])
                    or [k for k in fits if self.defs[k]["file"] == file and not of] or fits)
            for key in best if len(best) <= 4 else ():
                if len(best) == 1 or last not in COMMON:
                    self._add(f"{file}::{scope}", key, line, "call", len(best) == 1)

    def _link(self) -> None:
        for name, data in self.files.items():
            for path, expr, _line in data["routes"]:
                key = f"{name}::{expr}" if f"{name}::{expr}" in self.defs else next(
                    (k for k, sure in self.resolve(name, "", expr, False) if sure), None)
                if key and key not in self.routes[path]:
                    self.routes[path].append(key)
        handed, waiting, given = self.handed, [], []      # parameters that are called; what is given to parameters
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
                    if slot and slot in target["params"]:
                        given.append((name, scope, value, line, (target["id"], slot)))
                if not found and "." not in expr:
                    first = self._first(name, scope, expr, 0)
                    if first and first[0] == "param":
                        waiting.append((source, first[1], line))
            for path, scope, line in data["urls"]:
                for key in self.routes.get(path, ()):
                    self._add(f"{name}::{scope}", key, line, "web", len(self.routes[path]) == 1)
            self._by_name(name, data.get("calls") or ())
        for _ in range(4):                           # an argument may be passed on again and again
            before = sum(len(v) for v in handed.values())
            for name, scope, value, line, slot in given:
                for key in self.values(name, scope, value, line):
                    handed[slot].setdefault(key, f"{name}::{scope}")
            if before == sum(len(v) for v in handed.values()):
                break
        for name, scope, value, line, slot in given:         # fit=fit: say what fit is at that place
            if not any(sure for _k, sure in self.resolve(name, scope, value, False)):
                for key in self.real(self.values(name, scope, value, line))[:4]:
                    self._add(f"{name}::{scope}", key, line, "in " + value, False)
        for source, slot, line in waiting:
            for key in self.real(handed.get(slot, ()))[:4]:
                self._add(source, key, line, "handed in", False)
            if not handed.get(slot):
                self.out[source].append({"from": source, "to": "", "line": line, "how": "unknown", "sure": False,
                                         "name": slot[1]})
        for links in self.out.values():
            links.sort(key=lambda x: x["line"])
